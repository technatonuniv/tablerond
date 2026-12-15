"""Advisory release checks use fixture banners and metadata, never a real registry or installer."""
import json
import threading
from pathlib import Path
from unittest.mock import MagicMock, patch

from test_tablerond import Base, wait
from tablerond import cli_updates as updates, cli_versions as versions, clis, config


class Releases(Base):
    def setUp(self):
        super().setUp()
        self.now = 1800000000
        self.service = updates.Updates(now=lambda: self.now)
        self.addCleanup(self.service.close)
        self.files = []
        for i in range(2):
            path = self.project / str(i) / "codex.exe"
            path.parent.mkdir()
            path.write_bytes(b"fixture")
            version = f"1.{i}.0"
            self.files.append(versions.details(path, versions.Probe((1, i, 0), path, "codex-cli " + version,
                                                                     version, versions.stamp(path))))
        ctx = patch.dict(clis.AGENT_INFO, {"codex": dict(exe=self.files[0]["exe"], candidates=self.files,
                                                       found=True, manual=True)}, clear=True)
        ctx.start()
        self.addCleanup(ctx.stop)

    def rows(self):
        return [r for r in self.service.status()["rows"] if r["agent"] == "codex"]

    def test_semver_order_and_unsupported_versions(self):
        labels = ["1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta", "1.0.0-beta.2",
                  "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0", "1.0.1"]
        self.assertEqual(sorted(reversed(labels), key=versions.order), labels)
        self.assertEqual(versions.order("1.0.0+a"), versions.order("1.0.0+b"))
        for bad in (None, "v1.0.0", "1.0", "1.2.3-00", "1.2.3-a.", "1.02.3", "1.0.0\n", "a" * 999):
            self.assertIsNone(versions.order(bad))
        for bad in (b"{}", b"[]", b'{"latest":"0.2.0-rc"}', b'{"latest":"1.0.0","latest":"1.0.1"}',
                    b'{"latest":"1.0.0","alpha":"2.0.0"}', b"x" * (updates.LIMIT + 1)):
            with self.assertRaises(ValueError):
                updates.parse("codex", bad)

    def test_identity_is_not_inferred_from_executable_name(self):
        path = Path(self.files[0]["exe"])
        self.assertEqual(versions.distribution(path, "1.0.0", "1.0.0"), "")
        self.assertEqual(versions.distribution(path, "1.0.0 (Claude Code)", "1.0.0"), "claude")
        desktop = self.project / "OpenAI/Codex/bin/0123456789abcdef/codex.exe"
        desktop.parent.mkdir(parents=True)
        desktop.write_bytes(b"sample")
        self.assertEqual(versions.distribution(desktop, "codex-cli 1.0.0", "1.0.0"), "desktop")
        gemini = self.project / "gemini/dist/index.js"
        gemini.parent.mkdir(parents=True)
        gemini.write_text("fixture")
        (gemini.parent.parent / "package.json").write_text(json.dumps(dict(
            name="@google/gemini-cli", version="2.0.0", bin={"gemini": "dist/index.js"})))
        self.assertEqual(versions.distribution(gemini, "2.0.0", "2.0.0"), "gemini")
        self.assertFalse(versions.distribution(gemini, "1.0.0", "1.0.0"))

    def test_pinned_local_remote_and_restart(self):
        with patch.object(updates, "fetch", return_value={"stable": "1.3.0", "preview": "1.4.0-alpha.2"}) as fetch:
            self.assertFalse(self.service.check("codex"))
            fetch.assert_not_called()
            self.service.preferences({"automatic": True})
            self.assertTrue(self.service.check("codex"))
            first, second = self.rows()
            self.assertEqual((first["installed"], first["local"], first["latest"]), ("1.0.0", "1.1.0", "1.3.0"))
            self.assertTrue(first["selected"])
            self.assertFalse(second["selected"])
            self.assertEqual(first["status"], "update")
            self.assertEqual(len(self.service.take_alerts()), 2)
            fresh = updates.Updates(now=lambda: self.now)
            self.assertFalse(fresh.check("codex"))
            self.assertTrue(fresh.check("codex", manual=True))
            self.assertEqual(fresh.take_alerts(), [])
            self.assertEqual(fetch.call_count, 2)
            self.now += updates.DAY
            self.assertTrue(fresh.check("codex"))
            self.service.preferences({"product": "codex", "channel": "preview"})
            self.assertEqual(self.rows()[0]["latest"], "1.4.0-alpha.2")
            self.assertEqual(clis.AGENT_INFO["codex"]["exe"], self.files[0]["exe"])
        for path in self.service.root.glob("cli-updates*"):
            self.assertNotIn(str(self.project).encode(), path.read_bytes())

    def test_failed_refresh_backoff_stale_changed_and_disabled(self):
        with patch.object(updates, "fetch", return_value={"stable": "1.0.0"}):
            self.service.check("codex", manual=True)
        self.assertEqual([x["status"] for x in self.rows()], ["current", "ahead"])
        self.now += 4
        with patch.object(updates, "fetch", side_effect=TimeoutError) as fetch:
            self.service.check("codex", manual=True)
            self.assertFalse(self.service.check("codex", manual=True))
            self.assertEqual(fetch.call_count, 1)
            first = self.rows()[0]
            self.assertTrue(first["stale"] and first["failed"])
            self.assertEqual(first["latest"], "1.0.0")
            self.now += 61
            self.assertFalse(self.service.check("codex"))
            self.assertTrue(self.service.check("codex", manual=True))
        Path(first["exe"]).write_bytes(b"changed installation")
        self.assertEqual(self.rows()[0]["status"], "unknown")
        self.assertTrue(self.rows()[0]["changed"])

    def test_deduplicate_across_two_instances(self):
        started, release = threading.Event(), threading.Event()

        def metadata(product):
            started.set()
            release.wait(5)
            return {"stable": "1.0.0"}

        with patch.object(updates, "fetch", side_effect=metadata) as fetch:
            self.service.refresh({"id": self.rows()[0]["id"]})
            try:
                self.assertTrue(started.wait(3))
                self.assertFalse(updates.Updates(now=lambda: self.now).check("codex", manual=True))
                self.service.refresh({"id": ""})
            finally:
                release.set()
            self.assertTrue(wait(lambda: not self.service.pending))
            self.assertEqual(fetch.call_count, 1)

    def test_startup_daily_refresh_and_disabling_on_a_running_server(self):
        worker = threading.Thread(target=self.service.automatic, daemon=True)
        with patch.object(updates, "fetch", return_value={"stable": "1.5.0"}) as fetch:
            worker.start()
            try:
                self.service.preferences({"automatic": True})
                self.assertTrue(wait(lambda: fetch.call_count == 1 and not self.service.pending))
                self.now += updates.DAY - 1
                self.service.wake.set()
                self.assertTrue(wait(lambda: not self.service.wake.is_set()))
                self.assertEqual(fetch.call_count, 1)
                self.now += 1
                self.service.wake.set()
                self.assertTrue(wait(lambda: fetch.call_count == 2 and not self.service.pending))
                self.service.preferences({"automatic": False})
                self.now += updates.DAY
                self.service.wake.set()
                self.assertTrue(wait(lambda: not self.service.wake.is_set()))
            finally:
                self.service.close()
                worker.join(3)
            self.assertFalse(worker.is_alive())
            self.assertEqual(fetch.call_count, 2)

    def test_changed_binary_requires_rescan_prior_to_new_dispatch(self):
        record = clis.AGENT_INFO["codex"]
        record.update(stamp=self.files[0]["stamp"], verified=True, auth={"ok": True})
        self.assertEqual(clis.agent_exe("codex"), record["exe"])
        with patch.object(updates, "fetch", return_value={"stable": "3.0.0"}):
            self.service.check("codex", manual=True)
        self.assertTrue(record["verified"])
        Path(record["exe"]).write_bytes(b"new binary")
        with self.assertRaisesRegex(RuntimeError, "changed"):
            clis.agent_exe("codex")
        self.assertFalse(record["verified"])
        self.assertIsNone(record["auth"])
        with patch.object(clis, "auth_status") as auth:
            clis.refresh_auth("codex")
            auth.assert_not_called()

    def test_unstable_version_probe_cannot_select_an_executable(self):
        with patch.object(versions, "stamp", side_effect=["before", "after"]), patch.object(
                clis.subprocess, "run", return_value=MagicMock(returncode=0, stdout="codex-cli 1.0.0")):
            self.assertIsNone(clis.probe_version(Path(self.files[0]["exe"])))

    def test_pinned_restart_compares_previous_probes_without_executing_other_copies(self):
        primary = self.files[0]["exe"]
        selected = dict(clis.AGENT_INFO["codex"], candidates=self.files[:1])
        with patch.object(clis, "_full", return_value=selected), patch.object(clis, "chosen_path", return_value=Path(primary)):
            clis.set_path("codex", primary)
        saved = config.load_settings(config.SETTINGS_PATH)
        self.assertIn(self.files[1]["stamp"], saved["codex"]["copies"])
        with patch.dict(config.CFG, saved), patch.object(clis, "codex_models", return_value=([], "", "")), \
                patch.object(clis, "find_candidates", return_value=[Path(c["exe"]) for c in self.files]), \
                patch.object(clis.subprocess, "run") as process:
            process.return_value.returncode = 0
            process.return_value.stdout = "codex-cli 1.0.0"
            info = clis.detect_agent("codex")
            self.assertEqual(len(info["candidates"]), 2)
            self.assertEqual(process.call_count, 1)
            self.assertEqual(process.call_args.args[0], [primary, "--version"])
            Path(self.files[1]["exe"]).write_bytes(b"replaced")
            self.assertEqual(len(clis.detect_agent("codex")["candidates"]), 1)

    def test_transport_no_private_inputs_and_demo_never_connects(self):
        conn = MagicMock()
        response = conn.getresponse.return_value.__enter__.return_value
        response.read.return_value = b'{"latest":"1.2.3","alpha":"1.2.4-alpha.1"}'
        response.status, response.length = 200, 0
        response.getheader.return_value = "identity"
        with patch.object(updates.network, "public_connection", return_value=conn) as open_url, \
                patch.object(clis, "probe_version") as probe:
            self.service.check("codex", manual=True)
            url = open_url.call_args.args[0]
            self.assertEqual(url.hostname, "registry.npmjs.org")
            conn.request.assert_called_once_with("GET", "/-/package/@openai%2Fcodex/dist-tags",
                                                 headers={"Accept": "application/json", "Connection": "close"})
            for failure in (302, 500):
                response.status = failure
                with self.assertRaises(ValueError):
                    updates.fetch("codex")
            open_url.reset_mock()
            demo = updates.Updates(demo=True)
            demo.refresh({"id": ""})
            self.assertTrue(wait(lambda: not demo.pending))
            open_url.assert_not_called()
            probe.assert_not_called()
            self.assertIn("desktop", [x["distribution"] for x in demo.status()["rows"]])
            with self.assertRaises(ValueError):
                demo.refresh({"id": "", "url": "https://not-allowed.invalid"})
            self.assertFalse(config.CFG.get("demo"))
