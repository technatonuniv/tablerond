"""Local meaning search with multilingual-e5-small in ONNX on the CPU (docs/CHAT_EXCHANGE.md §13).

The optional `semantic` package (see `packages`) supplies onnxruntime, NumPy and the model files. This module
imports neither until `load()` is called, so the base application never needs them. The tokenizer is read
from the model's own `tokenizer.json` (SentencePiece Unigram with a precompiled normalization map), so no
tokenizer package is needed; it follows the reference implementation step by step:

1. normalization: the precompiled map (longest-first lookup in a Darts double array), then runs of spaces
   collapse to one;
2. pre-tokenization: spaces become U+2581 and a leading one is added (Metaspace), each U+2581 starts a word;
3. Unigram: the most probable segmentation of each word (Viterbi), unknown characters become `<unk>` with
   a penalized score and neighbouring unknowns fuse;
4. `<s> … </s>` around the pieces, truncated to the model's 512 positions.

E5 expects "query: " and "passage: " prefixes; vectors are the attention-masked mean of the last hidden
state, normalized to unit length.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import re
import struct
import unicodedata

MODEL = "intfloat/multilingual-e5-small"
REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
FILES = ("model.onnx", "tokenizer.json")
DIMENSION = 384
MAX_TOKENS = 512
UNK_PENALTY = 10.0
SPACE = "\u2581"
PREFIX = {"query": "query: ", "passage": "passage: "}


class Unavailable(RuntimeError):
    """The semantic package or its model files are not installed."""


class _Charsmap:
    """SentencePiece's precompiled normalization: a Darts double array over UTF-8 prefixes whose values
    point into a blob of NUL-terminated replacements."""

    def __init__(self, blob: bytes):
        size = struct.unpack_from("<I", blob)[0]
        self.units = struct.unpack_from(f"<{size // 4}I", blob, 4)
        self.normalized = blob[4 + size:]

    def _first(self, key: bytes) -> int | None:
        units, pos = self.units, 0
        unit = units[0]
        pos ^= (unit >> 10) << ((unit & (1 << 9)) >> 6)
        for c in key:
            if c == 0:
                break
            pos ^= c
            unit = units[pos]
            if unit & ((1 << 31) | 0xFF) != c:
                return None
            pos ^= (unit >> 10) << ((unit & (1 << 9)) >> 6)
            if (unit >> 8) & 1:
                # The reference takes the first (shortest) match, not the longest.
                return units[pos] & ((1 << 31) - 1)
        return None

    def transform(self, chunk: str) -> str | None:
        index = self._first(chunk.encode("utf-8"))
        if index is None:
            return None
        end = self.normalized.index(b"\0", index)
        return self.normalized[index:end].decode("utf-8")

    def __call__(self, text: str) -> str:
        out, i = [], 0
        while i < len(text):
            # A character with its combining marks stands for the reference's grapheme cluster.
            j = i + 1
            while j < len(text) and unicodedata.combining(text[j]):
                j += 1
            cluster = text[i:j]
            replaced = self.transform(cluster) if len(cluster.encode("utf-8")) < 6 else None
            if replaced is not None:
                out.append(replaced)
            else:
                for ch in cluster:
                    one = self.transform(ch)
                    out.append(ch if one is None else one)
            i = j
        return "".join(out)


class Tokenizer:
    def __init__(self, path: Path):
        spec = json.loads(Path(path).read_text(encoding="utf-8"))
        model = spec["model"]
        if model.get("type") != "Unigram":
            raise Unavailable("unsupported tokenizer model")
        normalizers = spec["normalizer"]["normalizers"]
        self.charsmap = _Charsmap(base64.b64decode(normalizers[0]["precompiled_charsmap"]))
        self.pieces = {piece: (i, score) for i, (piece, score) in enumerate(model["vocab"])}
        self.unk = model["unk_id"]
        self.unk_score = min(score for _, score in model["vocab"]) - UNK_PENALTY
        self.longest = max(len(p) for p in self.pieces)
        special = {t["content"]: t["id"] for t in spec["added_tokens"]}
        self.bos, self.eos, self.pad = special["<s>"], special["</s>"], special["<pad>"]

    def normalize(self, text: str) -> str:
        return re.sub(" {2,}", " ", self.charsmap(text))

    def words(self, text: str) -> list[str]:
        text = text.replace(" ", SPACE)
        if not text.startswith(SPACE):
            text = SPACE + text
        return [w for w in re.split(f"(?={SPACE})", text) if w]

    def _viterbi(self, word: str) -> list[int]:
        n = len(word)
        best: list[tuple[float, int, int] | None] = [None] * (n + 1)  # score, start, id
        best[0] = (0.0, 0, -1)
        for start in range(n):
            if best[start] is None:
                continue
            base = best[start][0]
            found_single = False
            for end in range(start + 1, min(n, start + self.longest) + 1):
                hit = self.pieces.get(word[start:end])
                if hit is None:
                    continue
                if end == start + 1:
                    found_single = True
                score = base + hit[1]
                if best[end] is None or score > best[end][0]:
                    best[end] = (score, start, hit[0])
            if not found_single:
                score = base + self.unk_score
                if best[start + 1] is None or score > best[start + 1][0]:
                    best[start + 1] = (score, start, self.unk)
        ids, end = [], n
        while end > 0:
            _, start, piece = best[end]
            ids.append(piece)
            end = start
        ids.reverse()
        fused = []
        for piece in ids:
            if piece == self.unk and fused and fused[-1] == self.unk:
                continue
            fused.append(piece)
        return fused

    def encode(self, text: str, limit: int = MAX_TOKENS) -> list[int]:
        ids = []
        for word in self.words(self.normalize(text)):
            ids += self._viterbi(word)
            if len(ids) >= limit - 2:
                break
        return [self.bos] + ids[:limit - 2] + [self.eos]


class E5:
    """The `library_search.Embedder` for the installed model. Inference runs on the CPU with a bounded number
    of threads, so a background index job leaves the machine usable."""

    def __init__(self, folder: Path, threads: int | None = None):
        try:
            import numpy  # noqa: F401 — from the optional package
            import onnxruntime
        except ImportError as exc:
            raise Unavailable("the semantic package is not installed") from exc
        folder = Path(folder)
        missing = [name for name in FILES if not (folder / name).is_file()]
        if missing:
            raise Unavailable("model files are missing: " + ", ".join(missing))
        self.tokenizer = Tokenizer(folder / "tokenizer.json")
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = threads or max(1, min(4, (os.cpu_count() or 2) // 2))
        options.inter_op_num_threads = 1
        self.session = onnxruntime.InferenceSession(str(folder / "model.onnx"), options,
                                                    providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.session.get_inputs()}
        self.config = {"model": MODEL, "version": REVISION, "tokenizer": "unigram:tokenizer.json",
                       "dimension": DIMENSION, "normalization": "l2", "pooling": "mean",
                       "prefixes": [PREFIX["query"], PREFIX["passage"]], "max_tokens": MAX_TOKENS}

    def encode(self, texts: list[str], kind: str) -> list[list[float]]:
        import numpy as np
        if kind not in PREFIX:
            raise ValueError("kind must be query or passage")
        if not texts:
            return []
        rows = [self.tokenizer.encode(PREFIX[kind] + text) for text in texts]
        width = max(len(r) for r in rows)
        ids = np.full((len(rows), width), self.tokenizer.pad, dtype=np.int64)
        mask = np.zeros((len(rows), width), dtype=np.int64)
        for i, r in enumerate(rows):
            ids[i, :len(r)] = r
            mask[i, :len(r)] = 1
        feed = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self.inputs:
            feed["token_type_ids"] = np.zeros_like(ids)
        hidden = self.session.run(None, feed)[0]
        weights = mask[:, :, None].astype(hidden.dtype)
        pooled = (hidden * weights).sum(axis=1) / np.clip(weights.sum(axis=1), 1e-9, None)
        pooled /= np.clip(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12, None)
        return pooled.astype(float).tolist()


def load(folder: Path | None) -> E5 | None:
    """The embedder when the package and model are installed, else None (text search stays available)."""
    if folder is None:
        return None
    try:
        return E5(folder)
    except Unavailable:
        return None
