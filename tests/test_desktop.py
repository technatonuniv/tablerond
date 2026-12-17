"""The desktop window shell: in-process handlers, change signals, documents, layout and lifecycle."""
import json
import re
import unittest

from desktop_support import DesktopCase, HAVE_QT, skip
from test_tablerond import wait
from tablerond import config


@skip
class Shell(DesktopCase):
    def test_handlers_run_in_process_with_json_copies(self):
        result = self.ctx.backend.call("/api/tree")
        self.assertEqual(result["projects"][0]["id"], self.pid)
        got = []
        self.ctx.call("/api/meta", {}, got.append)
        self.assertTrue(self.pump(lambda: got))
        self.assertIn("agents", got[0])
        errors = []
        self.ctx.call("/api/chat/say", {"chat": "missing/none", "text": "x"}, None, errors.append)
        self.assertTrue(self.pump(lambda: errors))

    def test_stale_results_for_a_slot_are_dropped(self):
        seen = []
        self.ctx.run(lambda: (__import__("time").sleep(0.3), "old")[1], seen.append, slot="s")
        self.ctx.run(lambda: "new", seen.append, slot="s")
        self.pump(lambda: False, 0.8)
        self.assertEqual(seen, ["new"])

    def test_room_changes_reach_the_window_without_polling(self):
        revs = []
        self.ctx.changes.changed.connect(revs.append)
        self.room.touch()
        self.assertTrue(self.pump(lambda: revs))

    def test_documents_split_detach_and_restore(self):
        from tablerond.desktop_widgets import GUIDE_CHAPTERS, Guide, open_guide
        doc = self.ctx.open(Guide(self.ctx))
        self.assertIs(self.ctx.open(Guide(self.ctx)), doc)  # one document per key
        self.assertEqual(doc.index.count(), len(GUIDE_CHAPTERS))
        self.assertIs(open_guide(self.ctx, "library"), doc)
        self.assertEqual(doc.index.currentRow(), GUIDE_CHAPTERS.index("library"))
        self.window.save_layout()
        saved = json.loads(self.window.prefs.value("documents"))
        self.assertIn("guide", saved[0])
        self.window.documents.detach(doc)
        self.assertEqual([w.doc.key for w in self.window.documents.windows], ["guide"])

    def test_close_with_running_work_asks_and_never_confirms(self):
        from tablerond import desktop_app
        self.assertEqual(desktop_app.active_work(self.ctx), 0)
        self.window._ask_running = lambda n: "cancel"
        chat, _ = self.start()
        if wait(lambda: chat.busy, 2):
            self.window.close()
            self.assertTrue(self.window.isVisible())

    def test_single_instance_name_depends_on_the_data_folder(self):
        from tablerond import desktop_app
        first = desktop_app.instance_name()
        config.SETTINGS_PATH = config.SETTINGS_PATH.parent.parent / "other" / "settings.json"
        self.assertNotEqual(first, desktop_app.instance_name())


@unittest.skipUnless(HAVE_QT, "PySide6 is not installed")
class Shared(unittest.TestCase):
    def test_icons_match_the_page(self):
        from tablerond.desktop_core import ICONS
        source = (config.WEB / "app.js").read_text(encoding="utf-8")
        block = source[source.index("const ICONS = {"):source.index("};", source.index("const ICONS = {"))]
        page = dict(re.findall(r"(\w+): '([^']+)'", block))
        self.assertEqual(page, ICONS)

    def test_texts_fall_back_and_translate_errors(self):
        from tablerond.desktop_core import Text
        text = Text("de")
        self.assertNotEqual(text.lib("library"), "library")
        self.assertEqual(text.error(ValueError("libraryExpired")), text.lib("libraryExpired"))
        self.assertEqual(Text("xx").lang, "en")


@skip
class Untrusted(DesktopCase):
    def test_tooltips_links_and_highlights_never_turn_content_into_markup(self):
        from unittest.mock import patch
        from tablerond.desktop_chat_tools import highlighted
        from tablerond.desktop_widgets import open_external, plain_tip
        self.assertEqual(plain_tip('<img src="file:///x">&'),
                         "<p style='white-space:pre-wrap'>&lt;img src=&quot;file:///x&quot;&gt;&amp;</p>")
        with patch("tablerond.desktop_widgets.QDesktopServices.openUrl") as opened:
            for url in ("file:///C:/Windows/notepad.exe", "javascript:alert(1)", "ms-settings:", "https://", ""):
                self.assertFalse(open_external(self.ctx, None, url, ask=False))
            self.assertTrue(open_external(self.ctx, None, "https://example.com/a", ask=False) is not False)
            self.assertEqual(opened.call_count, 1)
        widget = highlighted("Tom & Jerry <b>", "amp b")
        self.assertEqual(widget.text(), "Tom &amp; Jerry &lt;<b><u>b</u></b>&gt;")


class Strings(unittest.TestCase):
    def test_every_literal_key_of_the_window_is_in_the_packs(self):
        """A key the window asks for but no pack holds would show up raw; the packs hold the same keys everywhere."""
        from tablerond import languages
        english = languages.pack("en")
        groups = {"t": "ui", "lt": "library", "tt": "team", "dt": "desktop", "demo": "teamDemo", "system": "text"}
        pattern = re.compile(r"\.(t|lt|tt|dt|demo|system)\(\"([^\"]+)\"[,)]")
        missing = []
        for path in sorted((config.HOME / "tablerond").glob("desktop_*.py")):
            for method, key in pattern.findall(path.read_text(encoding="utf-8")):
                if key not in english[groups[method]]:
                    missing.append(f"{path.name}: {groups[method]}.{key}")
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
