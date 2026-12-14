"""Credential lifecycle checks use disposable secrets, never a provider key or a real desktop keyring."""
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from test_tablerond import Base
from tablerond import config, key_store, providers, server


class StoredKeys(Base):
    def setUp(self):
        super().setUp()
        self.addCleanup(providers._KEYS.clear)
        self.secret = secrets.token_urlsafe(50)
        self.args = dict(op="add", provider="kimi", model="fixture", key=self.secret, remember=True)
        self.path = config.storage() / "api.json"

    def test_remember_is_opt_in_and_failures_never_store_plaintext(self):
        with patch.object(key_store, "backend", return_value=""):
            with self.assertRaises(key_store.Unavailable):
                providers.configure(self.args)
            self.assertFalse(self.path.exists())
            ident = providers.configure(dict(self.args, remember=False))
            self.assertNotIn(self.secret, self.path.read_text("utf8"))
            with self.assertRaises(key_store.Unavailable):
                providers.configure(dict(op="edit", id=ident, remember=True))
            self.assertTrue(providers.ready(providers.profile(ident)))
            providers._KEYS.clear()
            providers.reload_profiles()
            self.assertFalse(providers.ready(providers.profile(ident)))
        with self.assertRaises(ValueError):
            providers.configure(dict(self.args, remember="false"))
        with self.assertRaises(ValueError):
            providers.configure(dict(self.args, provider="ollama", key=""))
        config.CFG["demo"] = True
        with patch.object(key_store, "protect") as store, patch.object(key_store, "restore") as restore:
            with self.assertRaises(ValueError):
                providers.configure(self.args)
            providers.reload_profiles()
            store.assert_not_called()
            restore.assert_not_called()

    def test_saved_key_lifecycle_for_each_external_vault(self):
        for kind in ("keychain", "secret-service"):
            vault = {}

            def external(service, op, binding, nonce, data=b""):
                self.assertEqual(service, kind)
                slot = binding, nonce
                if op == "store":
                    vault[slot] = data
                elif op == "clear":
                    vault.pop(slot)
                else:
                    return vault.get(slot, b"")

            with self.subTest(kind=kind), patch.object(key_store, "backend", return_value=kind), \
                    patch.object(key_store, "_external", side_effect=external):
                ident = providers.configure(dict(self.args, remember=False))
                edit = dict(op="edit", id=ident)
                providers.configure(dict(edit, remember=True))
                first = providers.profile(ident)
                self.assertEqual(len(vault), 1)
                self.assertNotIn(self.secret, self.path.read_text("utf8"))
                self.assertNotIn(first["vault"], json.dumps(server.meta()))
                self.assertTrue(server.meta()["agents"][ident]["remembered"])
                for changed in (dict(first, model="another"), dict(first, provider="glm"), dict(first, id="other")):
                    with self.assertRaises(key_store.Unavailable):
                        key_store.restore(changed)
                with patch.object(config, "write_json", side_effect=OSError):
                    with self.assertRaises(OSError):
                        providers.configure(dict(edit, key="changed-secret"))
                self.assertEqual(len(vault), 1)
                self.assertEqual(key_store.restore(first), self.secret)
                providers.configure(dict(edit, daily=5))
                self.assertEqual(providers.profile(ident)["vault"], first["vault"])
                providers.configure(dict(edit, key="changed-secret"))
                self.assertEqual(len(vault), 1)
                providers._KEYS.clear()
                with patch.object(key_store, "restore", side_effect=key_store.Unavailable):
                    providers.reload_profiles()
                    self.assertFalse(providers.ready(providers.profile(ident)))
                providers.reload_profiles()
                self.assertEqual(providers.reserve(providers.profile(ident), 0)[1], "changed-secret")
                providers.configure(dict(edit, remember=False))
                self.assertFalse(vault)
                self.assertTrue(providers.ready(providers.profile(ident)))
                providers.configure(dict(edit, remember=True))
                providers.configure(dict(op="lock", id=ident))
                providers.reload_profiles()
                self.assertFalse(vault)
                self.assertFalse(providers.ready(providers.profile(ident)))
                providers.configure(dict(edit, key=self.secret, remember=True))
                providers.configure(dict(op="remove", id=ident))
                self.assertFalse(vault)
                self.assertNotIn(ident, providers.profiles())

    def test_secret_tool_uses_pipe_and_no_key_in_process_arguments(self):
        with patch.object(subprocess, "run") as run:
            run.return_value.returncode = 0
            key_store._external("secret-service", "store", b"fixture", "01" * 16, self.secret.encode())
            self.assertNotIn(self.secret, repr(run.call_args.args))
            self.assertEqual(run.call_args.kwargs["input"], self.secret.encode())
            self.assertFalse(run.call_args.kwargs.get("shell"))
            self.assertEqual(run.call_args.kwargs["stderr"], subprocess.DEVNULL)

    def test_windows_protected_key_across_processes(self):
        if os.name != "nt":
            self.skipTest("DPAPI requires Windows")
        ident = providers.configure(self.args)
        saved = providers.profile(ident)
        self.assertTrue(saved["vault"].startswith("dpapi:"))
        self.assertNotIn(self.secret, self.path.read_text("utf8"))
        self.assertNotIn(saved["vault"], json.dumps(server.meta()))
        # Only pass a synthetic credential on a pipe. Never log the recovered key.
        script = """import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from tablerond import config, providers
config.SETTINGS_PATH=Path(sys.argv[2])
providers.reload_profiles()
p=providers.profile(sys.argv[3])
print(providers.ready(p) and providers.reserve(p,0)[1]==sys.stdin.read())"""
        args = [sys.executable, "-I", "-B", "-c", script, str(Path(__file__).resolve().parents[1]),
                str(config.SETTINGS_PATH), ident]
        self.assertEqual(subprocess.check_output(args, input=self.secret.encode(), timeout=20).strip(), b"True")
        for changed in (dict(saved, model="other"), dict(saved, provider="glm"), dict(saved, id="other"),
                        dict(saved, vault="dpapi:broken")):
            with self.assertRaises(key_store.Unavailable):
                key_store.restore(changed)
        with patch.object(config, "storage", return_value=self.project):
            with self.assertRaises(key_store.Unavailable):
                key_store.restore(saved)
        providers.configure(dict(op="edit", id=ident, key="replacement-key"))
        providers._KEYS.clear()
        providers.reload_profiles()
        current = providers.profile(ident)
        self.assertEqual(providers.reserve(current, 0)[1], "replacement-key")
        with self.assertRaises(ValueError):
            providers.reserve(saved, 0)
        providers.configure(dict(op="lock", id=ident))
        self.assertNotIn("dpapi:", self.path.read_text("utf8"))
        self.assertEqual(subprocess.check_output(args, input=self.secret.encode(), timeout=20).strip(), b"False")
