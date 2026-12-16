"""Password protection of a portable archive (docs/CHAT_EXCHANGE.md §10, private transfer).

Container `TRLIBENC` version 1: a header with versioned parameters (scrypt for the key, AES-256-GCM,
block size, nonce prefix), then length-prefixed blocks. Each block's nonce is the prefix, its counter and a
final flag, and every block authenticates the header, so reordering, truncation, an extra block or a
missing end are all detected. Decryption writes to a private file that is published only after the last
block verified. A password is passed as bytes in memory, never logged, stored or put on a command line.

The cipher comes from the reviewed encryption package once the maintainer approves it (§15 allowlist).
Without it `available()` is False and encryption refuses: there is never a fallback to plaintext.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import struct

MAGIC = b"TRLIBENC"
VERSION = 1
BLOCK = 1024 * 1024
TAG = 16
KDF = {"name": "scrypt", "n": 2 ** 17, "r": 8, "p": 1}
MAX_HEADER = 4096


class Unavailable(RuntimeError):
    """No reviewed authenticated encryption implementation is installed."""


class DecryptError(ValueError):
    """Wrong password, a damaged or incomplete file, or an unsupported version."""


def _backend():
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # optional, reviewed package
    except ImportError:
        return None
    return AESGCM


def available() -> bool:
    return _backend() is not None


def _key(password: bytes, salt: bytes, kdf: dict) -> bytes:
    if kdf.get("name") != "scrypt" or not all(isinstance(kdf.get(k), int) for k in ("n", "r", "p")):
        raise DecryptError("unsupported key derivation")
    if kdf["n"] > 2 ** 20 or kdf["r"] > 32 or kdf["p"] > 16:
        raise DecryptError("key derivation parameters out of range")
    return hashlib.scrypt(password, salt=salt, n=kdf["n"], r=kdf["r"], p=kdf["p"], dklen=32,
                          maxmem=256 * 1024 * 1024)


def _nonce(prefix: bytes, counter: int, final: bool) -> bytes:
    return prefix + struct.pack(">I", counter) + (b"\x01" if final else b"\x00")


def encrypt(source: Path, target: Path, password: bytes, *, aead=None, kdf: dict | None = None) -> dict:
    """Encrypt `source` into a new file `target` (never overwriting)."""
    cipher_class = aead or _backend()
    if cipher_class is None:
        raise Unavailable("password protection needs the reviewed encryption package")
    if not password:
        raise ValueError("a password is required")
    params = dict(kdf or KDF)
    salt, prefix = secrets.token_bytes(16), secrets.token_bytes(7)
    header = json.dumps({"v": VERSION, "kdf": {**params, "salt": base64.b64encode(salt).decode()},
                         "cipher": "AES-256-GCM", "block": BLOCK, "prefix": base64.b64encode(prefix).decode()},
                        sort_keys=True).encode()
    aad = hashlib.sha256(MAGIC + header).digest()
    cipher = cipher_class(_key(password, salt, params))
    size = source.stat().st_size
    blocks = max(1, -(-size // BLOCK))
    try:
        with open(source, "rb") as src, open(target, "xb") as out:
            out.write(MAGIC + struct.pack(">I", len(header)) + header)
            for counter in range(blocks):
                data = src.read(BLOCK)
                sealed = cipher.encrypt(_nonce(prefix, counter, counter == blocks - 1), data, aad)
                out.write(struct.pack(">I", len(sealed)) + sealed)
            if src.read(1):
                raise OSError("the source grew while it was encrypted")
            out.flush()
            os.fsync(out.fileno())
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return {"path": str(target), "bytes": target.stat().st_size, "blocks": blocks}


def is_encrypted(path: Path) -> bool:
    with open(path, "rb") as handle:
        return handle.read(len(MAGIC)) == MAGIC


def decrypt(source: Path, target: Path, password: bytes, *, aead=None) -> dict:
    """Decrypt into a new private file; it exists only if every block and the end verified."""
    cipher_class = aead or _backend()
    if cipher_class is None:
        raise Unavailable("opening a protected archive needs the reviewed encryption package")
    temp = target.with_name(target.name + f".{secrets.token_hex(4)}.part")
    try:
        with open(source, "rb") as src:
            if src.read(len(MAGIC)) != MAGIC:
                raise DecryptError("not a protected Tablerond archive")
            (length,) = struct.unpack(">I", src.read(4))
            if length > MAX_HEADER:
                raise DecryptError("damaged header")
            header_bytes = src.read(length)
            try:
                header = json.loads(header_bytes)
            except ValueError as exc:
                raise DecryptError("damaged header") from exc
            if header.get("v") != VERSION or header.get("cipher") != "AES-256-GCM":
                raise DecryptError("unsupported protection version")
            block = header.get("block")
            if not isinstance(block, int) or not 0 < block <= 64 * 1024 * 1024:
                raise DecryptError("damaged header")
            prefix = base64.b64decode(header["prefix"])
            kdf = dict(header["kdf"])
            salt = base64.b64decode(kdf.pop("salt"))
            aad = hashlib.sha256(MAGIC + header_bytes).digest()
            cipher = cipher_class(_key(password, salt, kdf))
            counter, finished = 0, False
            with open(temp, "xb") as out:
                while True:
                    size_bytes = src.read(4)
                    if not size_bytes:
                        break
                    if finished or len(size_bytes) != 4:
                        raise DecryptError("data after the end, or a damaged block")
                    (size,) = struct.unpack(">I", size_bytes)
                    if size > block + TAG:
                        raise DecryptError("damaged block")
                    sealed = src.read(size)
                    if len(sealed) != size:
                        raise DecryptError("the file is incomplete")
                    plain = None
                    for final in (False, True):
                        try:
                            plain = cipher.decrypt(_nonce(prefix, counter, final), sealed, aad)
                            finished = final
                            break
                        except Exception:
                            continue
                    if plain is None:
                        raise DecryptError("wrong password or damaged data")
                    out.write(plain)
                    counter += 1
                if not finished:
                    raise DecryptError("the file is incomplete")
                out.flush()
                os.fsync(out.fileno())
        if target.exists():
            raise FileExistsError(target)
        os.replace(temp, target)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    return {"path": str(target), "blocks": counter}
