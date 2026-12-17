"""Chats in the desktop window: the project tree, starting a chat, live messages, sending, message actions,
chat options, export and search — through the real widgets and the same handlers as the page."""
from pathlib import Path

from desktop_support import DesktopCase, skip
from test_tablerond import wait


@skip
class Chats(DesktopCase):
    def chats(self):
        return self.section("chats")

    def open_chat(self, key):
        self.chats().open_chat(key)
        doc = self.ctx.find("chat:" + key)
        self.assertTrue(self.pump(lambda: doc.view is not None, 5))
        return doc

    def test_tree_lists_projects_and_chats(self):
        chat, key = self.start(max_run=2)
        tree = self.chats()._tree
        tree.refresh()
        def item():
            top = tree.tree.topLevelItem(0)
            child = top.child(0) if top and top.childCount() else None
            return child if child and child.data(0, 256) == key else None
        self.assertTrue(self.pump(lambda: (tree.refresh(), item())[1] is not None, 5))
        item = item()
        tree.open_item(item)
        self.assertIsNotNone(self.ctx.find("chat:" + key))

    def test_new_chat_form_starts_a_chat_and_opens_it(self):
        self.chats().new_chat()
        doc = self.ctx.find("new")
        self.assertTrue(self.pump(lambda: doc.topic is not None, 5))
        doc.form.update(members=["claude", "codex"], selected=True, max_run=2)
        doc.render()
        doc.topic.setPlainText("Pick a storage format")
        doc.start_chat()
        self.assertTrue(self.pump(lambda: any(d.key.startswith("chat:") for d in self.window.documents.all()), 5))
        chat_doc = next(d for d in self.window.documents.all() if d.key.startswith("chat:"))
        self.assertTrue(self.pump(lambda: len(chat_doc.widgets) >= 2, 10))
        self.assertEqual(chat_doc.view["title"][:4], "Pick")
        self.assertEqual(doc.form["topic"], "")  # the draft of the form is cleared after the start

    def test_messages_arrive_live_and_the_owner_can_send(self):
        chat, key = self.start(max_run=2)
        doc = self.open_chat(key)
        ok = wait(lambda: chat.status() == "paused", 10)
        self.assertTrue(ok, (chat.status(), chat.busy, chat.paused, [m.get("who") for m in chat.state["messages"]], chat.state["queue"]))
        self.assertTrue(self.pump(lambda: len(doc.widgets) >= 3, 5))
        doc.input.setPlainText("Owner note")
        doc.send()
        self.assertTrue(self.pump(lambda: any(m.get("who") == "owner" and "Owner note" in m.get("text", "")
                                              for m in doc.messages.values()), 5))
        self.assertEqual(doc.input.toPlainText(), "")

    def test_pin_rename_options_and_delete(self):
        chat, key = self.start(max_run=1)
        doc = self.open_chat(key)
        self.assertTrue(wait(lambda: chat.status() == "paused", 10))
        self.assertTrue(self.pump(lambda: len(doc.messages) >= 2, 5))
        first = min(i for i, m in doc.messages.items() if m["who"] != "system")
        doc.act("pin", {"id": first})
        self.assertTrue(self.pump(lambda: first in (doc.view.get("pins") or []), 5))
        doc.act("rename", {"title": "Renamed"})
        self.assertTrue(self.pump(lambda: doc.view["title"] == "Renamed", 5))
        self.ctx.call("/api/chat/settings", {"chat": key, "web": True}, lambda r: None)
        self.assertTrue(self.pump(lambda: doc.view.get("web") is True, 5))
        from tablerond import desktop_chats
        desktop_chats.confirm = lambda *a, **k: True
        try:
            doc.delete()
            self.assertTrue(self.pump(lambda: self.ctx.find("chat:" + key) is None, 5))
        finally:
            from tablerond.desktop_widgets import confirm
            desktop_chats.confirm = confirm
        self.assertFalse(chat.dir.exists())

    def test_export_saves_only_where_the_owner_chose(self):
        chat, key = self.start(max_run=1)
        self.assertTrue(wait(lambda: chat.status() == "paused", 10))
        target = Path(self.tmp.name) / "export.md"
        from tablerond import desktop_chat_tools
        saved = desktop_chat_tools.save_file
        desktop_chat_tools.save_file = lambda *a, **k: str(target)
        try:
            desktop_chat_tools.export_chat(self.ctx, self.window, key, "md")
            self.assertTrue(self.pump(lambda: target.exists(), 5))
        finally:
            desktop_chat_tools.save_file = saved
        self.assertIn("Topic", target.read_text(encoding="utf-8"))

    def test_search_opens_the_chat_at_the_message(self):
        chat, key = self.start(topic="Unusual zebra topic", max_run=1)
        self.assertTrue(wait(lambda: chat.status() == "paused", 10))
        self.chats().search("zebra")
        doc = self.ctx.find("search:zebra")
        self.assertTrue(self.pump(lambda: doc.scroll.layout_.count() > 1, 5))
        doc.open_hit({"key": key, "id": 0})
        self.assertIsNotNone(self.ctx.find("chat:" + key))

    def test_drafts_survive_a_reopen(self):
        chat, key = self.start(max_run=1)
        doc = self.open_chat(key)
        doc.input.setPlainText("half-written")
        doc.closing()
        self.pump(lambda: False, 0.5)
        self.assertEqual(self.ctx.backend.call("/api/drafts", {}, method="GET").get(key), "half-written")

    def test_decisions_strip_collects_decision_lines(self):
        from tablerond.desktop_chat_tools import decision_pattern
        pattern = decision_pattern({"decisions": ["DECISION"]})
        found = [m.group(1).rstrip("*").strip() for m in pattern.finditer("text\n- **DECISION**: keep it*\nDECISION: two")]
        self.assertEqual(found, ["keep it", "two"])
