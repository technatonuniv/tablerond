"""CLI discovery and explicit path selection. All commands are disposable test fixtures."""
import os
from pathlib import Path
from unittest.mock import patch

from test_tablerond import Base
from tablerond import cli_paths, clis, config, registry, server


class CliPaths(Base):
    def setUp(self):
        super().setUp()
        self.root = self.project.parent / "Tools with spaces"
        self.root.mkdir()
        state = patch.dict(clis.AGENT_INFO)
        state.start()
        self.addCleanup(state.stop)

    def cli(self, name, version="1.2.3", folder=None, code=0):
        dest = folder or self.root
        dest.mkdir(exist_ok=True, parents=True)
        path = dest / (name + (".cmd" if config.IS_WIN else ""))
        path.write_text(f"@echo {name} {version}\n@exit /b {code}\n" if config.IS_WIN else
                        f"#!/bin/sh\necho {name} {version}\nexit {code}\n", encoding="ascii", newline="\n")
        path.chmod(0o755)
        return path

    def test_explicit_choices_persist_and_auto_uses_latest_again(self):
        for who in ("codex", "claude"):
            old = self.cli(who)
            new = self.cli(who, "2.0.0", self.root / "current")
            with patch.object(clis, "find_candidates", return_value=[old, new]):
                self.assertTrue(clis.set_path(who, f'"{old}"')["found"])
                self.assertTrue(clis.AGENT_INFO[who]["manual"])
                self.assertEqual(config.load_settings(config.SETTINGS_PATH)[who]["exe"], str(old))
                self.assertEqual(clis.detect_agent(who)["version"], "1.2.3")
                self.assertTrue(clis.set_path(who, "")["found"])
                self.assertEqual(clis.AGENT_INFO[who]["exe"], str(new))
                self.assertFalse(clis.AGENT_INFO[who]["manual"])
                self.assertEqual(config.load_settings(config.SETTINGS_PATH)[who]["exe"], "")

    def test_failed_probe_or_write_keeps_previous_choice(self):
        good = self.cli("codex")
        bad = self.cli("codex", "9.0.0", self.root / "failed", code=1)
        clis.set_path("codex", str(good))
        before = config.SETTINGS_PATH.read_bytes()
        for value in (str(bad), str(good) + " --help", good.name, str(self.root),
                      str(self.cli("other")), "\x00", str(self.root / "missing")):
            self.assertTrue(clis.set_path("codex", value)["invalid"])
        with patch.object(clis, "save_settings", side_effect=OSError):
            with self.assertRaises(OSError):
                clis.set_path("codex", str(self.cli("codex", "2.1.0", self.root / "new")))
        self.assertEqual(clis.AGENT_INFO["codex"]["exe"], str(good))
        self.assertEqual(config.CFG["codex"]["exe"], str(good))
        self.assertEqual(config.SETTINGS_PATH.read_bytes(), before)

    def test_custom_path_preserves_gemini_arguments_and_resets_verification(self):
        spec = registry.add_custom_agent(registry.GEMINI_PRESET)
        original = spec["argv"].copy()
        spec["verified"] = True
        program = self.cli("my-gemini")
        self.assertTrue(clis.set_path(spec["id"], str(program))["found"])
        self.assertEqual(spec["argv"], [str(program), *original[1:]])
        self.assertFalse(spec["verified"])
        self.assertEqual(spec["prompt"], "stdin")
        with patch.object(cli_paths, "search_dirs", return_value=[self.root]):
            self.assertFalse(clis.set_path(spec["id"], "")["found"])
        self.assertEqual(spec["argv"], original)
        spec["prompt"] = "arg"
        with self.assertRaises(ValueError):
            clis.set_path(spec["id"], str(program))

    def test_demo_unknown_or_api_cannot_run_a_file(self):
        path = self.cli("codex")
        with patch.object(clis, "_full") as probe:
            for name in ("api-" + "0" * 18, "unknown", "codex~2", None):
                with self.assertRaises(ValueError):
                    clis.set_path(name, str(path))
            config.CFG["demo"] = True
            with self.assertRaises(ValueError):
                clis.set_path("codex", str(path))
            probe.assert_not_called()

    def test_windows_desktop_direct_and_versioned_folders_are_bounded(self):
        root = self.root / "OpenAI/Codex/bin"
        for sub in ("", "0123456789abcdef", "other", "deep/0123456789abcdef"):
            (root / sub).mkdir(parents=True, exist_ok=True)
            (root / sub / "codex.exe").touch()
        self.assertEqual(list(cli_paths._desktop_copies(self.root)),
                         [root / "codex.exe", root / "0123456789abcdef/codex.exe"])

    def test_current_windows_path_can_override_a_stale_parent_environment(self):
        with patch.object(cli_paths, "IS_WIN", True), patch.object(cli_paths, "windows_value",
                side_effect=lambda name, machine=False: "" if machine else str(self.root)), \
                patch.object(os, "environ", {**os.environ, "PATH": "."}):
            self.assertIn(self.root, list(cli_paths.search_dirs("codex")))
            self.assertIn(self.root, list(cli_paths.search_dirs("gemini")))
        with patch.object(cli_paths, "search_dirs", return_value=[Path("."), self.root, self.root]):
            path = self.cli("fake")
            self.assertEqual(cli_paths.find_candidates("fake"), [path])

    def test_native_picker_and_manual_override_use_separate_actions(self):
        path = self.cli("codex")
        picked = []
        def select(title, *, file=False):
            picked.append(file)
            return str(path)
        _, routes = server.routes(self.room, picker=select)
        self.assertEqual(routes["/api/pick-cli"]({})["path"], str(path))
        self.assertEqual(config.CFG["codex"]["exe"], "")
        self.assertTrue(routes["/api/agents/path"]({"agent": "codex", "path": str(path)})["found"])
        routes["/api/pick-folder"]({})
        self.assertEqual(picked, [True, False])
