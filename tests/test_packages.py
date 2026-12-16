"""Optional components: pinned files, verified installs, resumable downloads, activation and rollback (§15)."""
import base64
import hashlib
import io
import json
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import threading
import unittest
from unittest import mock
import zipfile

from tablerond import config, packages, semantic

PLATFORM = "testos-x64"


def wheel(files: dict) -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return data.getvalue()


def entry(name: str, blob: bytes, url: str | None = None) -> dict:
    return {"package": name.split("-")[0], "version": "1.0", "file": name, "size": len(blob),
            "url": url or f"https://files.pythonhosted.org/packages/{name}", "sha256": hashlib.sha256(blob).hexdigest()}


class Base(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.saved = config.SETTINGS_PATH, list(sys.path), dict(packages._active)
        config.SETTINGS_PATH = self.root / "data" / "settings.json"
        self.v1 = wheel({"tr_fake_pkg/__init__.py": "VALUE = 1\n", "tr_fake_pkg-1.0.dist-info/METADATA": "Name: x\n"})
        self.lock = {"fake": {"purpose": "test", "packages": {"tr_fake_pkg": {"version": "1.0", "license": "MIT"}},
                              "wheels": {PLATFORM: [entry("tr_fake_pkg-1.0-py3-none-any.whl", self.v1)]}}}
        patches = [mock.patch.object(packages, "LOCK", self.lock),
                   mock.patch.object(packages, "platform_key", lambda: PLATFORM)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.downloads = self.root / "dl" / "nested"
        self.downloads.mkdir(parents=True)

    def tearDown(self):
        config.SETTINGS_PATH = self.saved[0]
        sys.path[:] = self.saved[1]
        packages._active.clear()
        packages._active.update(self.saved[2])
        sys.modules.pop("tr_fake_pkg", None)
        shutil.rmtree(self.root, ignore_errors=True)

    def put(self, blob=None, name="tr_fake_pkg-1.0-py3-none-any.whl"):
        (self.downloads / name).write_bytes(blob if blob is not None else self.v1)


class Packages(Base):
    def test_install_from_a_folder_verifies_and_activates(self):
        self.assertEqual(packages.missing("fake", self.root / "dl")[0]["problem"], "missing")
        self.put()
        result = packages.install("fake", self.root / "dl")  # found in a subfolder
        self.assertEqual(result, {"group": "fake", "installed": True, "restart": False})
        import tr_fake_pkg
        self.assertEqual(tr_fake_pkg.VALUE, 1)
        state = {s["group"]: s for s in packages.status()}["fake"]
        self.assertTrue(state["installed"] and state["active"])
        self.assertFalse((packages.home() / "fake").joinpath(".staging").exists())

    def test_changed_files_and_unsafe_wheels_are_refused(self):
        self.put(self.v1[:-1] + b"x")
        with self.assertRaisesRegex(ValueError, "different"):
            packages.install("fake", self.root / "dl")
        self.assertIsNone(packages.installed("fake"))
        evil = wheel({"../evil.py": "x"})
        self.lock["fake"]["wheels"][PLATFORM] = [entry("tr_fake_pkg-1.0-py3-none-any.whl", evil)]
        self.put(evil)
        with self.assertRaisesRegex(ValueError, "unsafe"):
            packages.install("fake", self.root / "dl")
        self.assertFalse((self.root / "data" / "packages" / "evil.py").exists())
        self.assertEqual([p.name for p in (packages.home() / "fake").iterdir()], [])  # staging removed

    def test_update_rollback_and_remove(self):
        self.put()
        packages.install("fake", self.root / "dl")
        first = packages._state()["fake"]["digest"]
        v2 = wheel({"tr_fake_pkg/__init__.py": "VALUE = 2\n"})
        self.lock["fake"]["wheels"][PLATFORM] = [entry("tr_fake_pkg-2.0-py3-none-any.whl", v2)]
        self.put(v2, "tr_fake_pkg-2.0-py3-none-any.whl")
        self.assertTrue(packages.install("fake", self.root / "dl")["restart"])  # the loaded one stays until restart
        self.assertEqual(packages._state()["fake"]["previous"], first)
        self.assertTrue(packages.rollback("fake")["restart"])
        self.assertEqual(packages._state()["fake"]["digest"], first)
        packages.remove("fake")
        self.assertNotIn("fake", packages._state())

    def test_unsupported_platform(self):
        self.lock["fake"]["wheels"] = {}
        self.assertFalse({s["group"]: s for s in packages.status()}["fake"]["supported"])
        with self.assertRaisesRegex(ValueError, "no pinned files"):
            packages.fetch("fake")


class Response(io.BytesIO):
    def __init__(self, data, status=200):
        super().__init__(data)
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class Download(Base):
    def opener(self, data, seen):
        outer = self

        class Opener:
            def open(self, request, timeout=None):
                seen.append(request.get_header("Range"))
                have = int(request.get_header("Range")[6:-1]) if request.get_header("Range") else 0
                return Response(data[have:], 206 if have else 200)
        return Opener()

    def test_fetch_resumes_verifies_and_installs(self):
        blob = self.v1
        seen, progress = [], []
        cancel = threading.Event()
        chunks = iter([True])

        def stop_once(done, total, name):
            progress.append(done)
            if next(chunks, False):
                cancel.set()  # the owner stops after the first block
        with mock.patch.object(packages, "CHUNK", 64), \
                mock.patch("urllib.request.build_opener", lambda *a: self.opener(blob, seen)):
            with self.assertRaises(packages.Cancelled):
                packages.fetch("fake", stop_once, cancel)
            part = packages.downloads() / "fake" / "tr_fake_pkg-1.0-py3-none-any.whl.part"
            self.assertEqual(part.stat().st_size, 64)
            result = packages.fetch("fake", lambda *a: progress.append(a[0]))
        self.assertTrue(result["installed"])
        self.assertEqual(seen, [None, "bytes=64-"])
        self.assertEqual(progress[-1], len(blob))
        self.assertFalse((packages.downloads() / "fake").exists())  # no second copy kept

    def test_fetch_rejects_substituted_bytes_and_foreign_hosts(self):
        with mock.patch("urllib.request.build_opener", lambda *a: self.opener(b"not the wheel", [])):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                packages.fetch("fake")
        self.assertIsNone(packages.installed("fake"))
        self.lock["fake"]["wheels"][PLATFORM][0]["url"] = "http://files.pythonhosted.org/x.whl"
        with self.assertRaisesRegex(ValueError, "allowed HTTPS"):
            packages.fetch("fake")


class Tokenizer(unittest.TestCase):
    """The Unigram tokenizer on a synthetic tokenizer.json (no model files needed)."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        units = struct.pack("<256I", *([0] * 256))  # a double array with no entries: nothing normalizes
        charsmap = base64.b64encode(struct.pack("<I", len(units)) + units + b"\0").decode()
        vocab = [["<s>", 0], ["<pad>", 0], ["</s>", 0], ["<unk>", 0], ["▁hello", -1], ["▁", -2],
                 ["h", -3], ["e", -3], ["l", -3], ["o", -3], ["▁hel", -1.5], ["lo", -1.5], ["▁world", -1]]
        spec = {"normalizer": {"type": "Sequence", "normalizers": [{"type": "Precompiled", "precompiled_charsmap": charsmap}]},
                "model": {"type": "Unigram", "unk_id": 3, "vocab": vocab},
                "added_tokens": [{"id": 0, "content": "<s>"}, {"id": 1, "content": "<pad>"}, {"id": 2, "content": "</s>"}]}
        (self.root / "tokenizer.json").write_text(json.dumps(spec), encoding="utf-8")
        self.tok = semantic.Tokenizer(self.root / "tokenizer.json")

    def test_best_segmentation_spaces_and_unknowns(self):
        self.assertEqual(self.tok.encode("hello  world"), [0, 4, 12, 2])  # ▁hello beats ▁hel + lo
        self.assertEqual(self.tok.encode("hello ßß"), [0, 4, 5, 3, 2])  # unknown characters fuse into one <unk>
        self.assertEqual(len(self.tok.encode("hello " * 1000, limit=16)), 16)

    def test_missing_package_or_model_keeps_text_search(self):
        self.assertIsNone(semantic.load(None))
        self.assertIsNone(semantic.load(self.root / "absent"))


if __name__ == "__main__":
    unittest.main()
