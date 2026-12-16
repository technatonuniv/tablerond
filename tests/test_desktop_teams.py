"""Teams in the desktop window: launch from the form through the exact preflight, the team page, a seat's exact
preview and simulated dispatch, owner controls, an owner intent's two-step preview, the working copies sheet,
the saved report and the encrypted backup format shared with the page."""
import json
from unittest.mock import patch

from desktop_support import DesktopCase, skip


@skip
class Teams(DesktopCase):
    demo = True  # stand-in connections only, no model is ever called

    def setUp(self):
        super().setUp()
        self.teams = self.section("teams")
        self.window.show_section("teams")

    def tearDown(self):
        for sheet in self.sheets():
            sheet.close()
        super().tearDown()

    def sheets(self):
        from tablerond.desktop_team_tools import Sheet
        return [w for w in self.app.topLevelWidgets() if isinstance(w, Sheet) and w.isVisible()]

    def press(self, parent, text):
        from PySide6.QtWidgets import QAbstractButton

        def found():  # widgets added to a shown layout become visible on the next event loop pass
            return [b for b in parent.findChildren(QAbstractButton) if b.text() == text and b.isVisible()
                    and b.isEnabled()]
        self.assertTrue(self.pump(lambda: bool(found()), 5),
                        (text, [(b.text(), b.isVisible(), b.isEnabled()) for b in parent.findChildren(QAbstractButton)],
                         len(self.sheets())))
        found()[-1].click()

    def launch(self):
        self.teams.create()
        self.assertTrue(self.pump(lambda: self.ctx.find("teams:new") is not None, 5))
        form = self.ctx.find("teams:new")
        form.name.setText("Desk team")
        form.objective.setPlainText("Explain the recovery")
        form.criteria.setPlainText("Show evidence")
        form.members[0]["task"] = "Lead"
        self.assertEqual(form.members[0]["profile"], "demo-local")
        form.preflight()
        self.assertTrue(self.pump(lambda: self.sheets(), 5), form.issue.text())
        sheet = self.sheets()[-1]
        self.press(sheet, self.ctx.tt("launch"))
        self.assertTrue(self.pump(lambda: any(d.key.startswith("team:") and d.state
                                              for d in self.window.documents.all()), 8))
        return next(d for d in self.window.documents.all() if d.key.startswith("team:"))

    def test_launch_preview_and_dispatch(self):
        doc = self.launch()
        self.assertIsNone(self.ctx.find("teams:new"))
        self.assertEqual(doc.title(), "Desk team")
        self.assertTrue(doc.state["ready"])
        seat, mode = doc.state["ready"][0]
        doc.preview_turn(seat, mode)
        self.assertTrue(self.pump(lambda: self.sheets(), 5))
        self.press(self.sheets()[-1], self.ctx.tt("simulate" if self.ctx.meta.get("demo") else "send"))
        self.assertTrue(self.pump(lambda: doc.state and doc.state["run"]["attempts"]
                                  and not doc.state["run"].get("active"), 10))
        self.assertTrue(self.pump(lambda: self.teams.nav.list.count() == 1
                                  and self.teams.nav.list.item(0).data(256), 5))

    def test_controls_and_owner_intent_previews(self):
        doc = self.launch()
        revision = doc.state["revision"]
        doc.control("pause")
        self.assertTrue(self.pump(lambda: doc.state["revision"] > revision, 5))
        self.assertEqual(doc.state["run"]["status"], "paused")
        from tablerond.desktop_team_controls import owner_intent, team_amend
        team_amend(self.ctx, doc, doc.state, doc.catalog, doc.refresh, "requirements")
        sheet = self.sheets()[-1]
        self.press(sheet, self.ctx.tt("preview"))
        self.assertTrue(self.pump(lambda: sheet.problem.isVisible(), 3))  # the reason is required first
        from PySide6.QtWidgets import QPlainTextEdit
        sheet.findChildren(QPlainTextEdit)[-1].setPlainText("Clearer wording")
        self.press(sheet, self.ctx.tt("preview"))
        self.assertTrue(self.pump(lambda: len(self.sheets()) == 2, 5))
        self.press(self.sheets()[-1], self.ctx.tt("amendConfirm"))
        self.assertTrue(self.pump(lambda: not self.sheets(), 5))
        owner_intent(self.ctx, doc, doc.state, doc.refresh, "x", "acknowledge", lambda: {"seat": "S1"})
        self.assertTrue(self.sheets())

    def test_views_report_and_restore(self):
        doc = self.launch()
        from tablerond.desktop_team_tools import local_report, team_insights, team_observer
        team_insights(self.ctx, doc, doc.state)
        team_observer(self.ctx, doc, doc.state)
        self.assertEqual(len(self.sheets()), 2)
        text = local_report(self.ctx, doc.state)
        self.assertIn("Explain the recovery", text)
        self.assertIsNotNone(self.teams.restore(doc.key))
        self.assertIsNone(self.teams.restore("teams:new"))

    def test_working_copies_sheet_opens_for_a_chat(self):
        from tablerond.desktop_copies import open_copies
        chat = self.room.new_chat(self.pid, "Copies", members=["claude", "codex"])
        chat.set_paused(True)
        copies = open_copies(self.ctx, self.window, chat=self.pid + "/" + chat.dir.name)
        self.assertTrue(self.pump(lambda: copies.catalog, 5))
        self.assertIn("copies", copies.catalog)

    def test_backup_format_round_trip(self):
        from tablerond import desktop_team_records as tools
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: F401
        except ImportError:
            self.skipTest("the encryption component is not installed")
        with patch.object(tools.hashlib, "pbkdf2_hmac", lambda *a: b"k" * 32):
            blob = tools.encrypt_record(json.dumps({"format": 1, "name": "x"}), "long enough secret")
            self.assertTrue(blob.startswith(b"TablerondBackup1"))
            self.assertEqual(json.loads(tools.decrypt_record(blob, "long enough secret")["content"])["name"], "x")
            with self.assertRaises(ValueError):
                tools.decrypt_record(blob[:-1] + bytes([blob[-1] ^ 1]), "long enough secret")

    def test_demo_simulation_runs_in_memory(self):
        from PySide6.QtWidgets import QPushButton
        from tablerond.desktop_teams import team_demo
        self.assertTrue(self.ctx.meta.get("demo"))
        team_demo(self.ctx, self.window)
        sheet = self.sheets()[-1]

        def shown(text):
            return any(b.text() == text and b.isVisible() and b.isEnabled() for b in sheet.findChildren(QPushButton))
        start = self.ctx.text.demo("start")
        self.assertTrue(self.pump(lambda: shown(start), 5))
        self.press(sheet, start)
        self.assertTrue(self.pump(lambda: shown(self.ctx.text.demo("more")), 5))
