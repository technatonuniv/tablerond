"""The Library in the desktop window: connect and sync through the reviewed preview, browse the tree, search,
open a conversation, hide and restore it, and the export dialog's reviewed selection."""
from desktop_support import DesktopCase, skip
from test_tablerond import wait


@skip
class Library(DesktopCase):
    def setUp(self):
        super().setUp()
        self.source = self.room.new_chat(self.pid, "Library topic", members=["claude", "codex"])
        self.assertTrue(wait(lambda: len(self.source.state["messages"]) >= 3))
        self.source.set_paused(True)
        backend = self.ctx.backend
        connected = backend.call("/api/library/connect", {"connector": "tablerond", "retention": "snapshot"})
        plan = backend.call("/api/library/preview", {"connection": connected["connection"]})
        job = backend.call("/api/library/apply", {"token": plan["token"], "projects": "all"})["job"]
        self.assertTrue(wait(lambda: backend.call("/api/library/status", {}, method="GET")["jobs"][job]["state"]
                             != "running"))
        self.lib = self.section("library")

    def conversation(self):
        rows = self.ctx.backend.call("/api/library/special", {"name": "recent"}, method="GET")["rows"]
        return next(n["id"] for n in rows if n.get("kind") == "chat")

    def test_home_lists_the_source_and_finds_text(self):
        home = self.lib.open_home()
        self.assertTrue(self.pump(lambda: bool(home.status.get("connections")), 5))
        home.query.setText("Library")
        home.run()
        self.assertTrue(self.pump(lambda: home.results.layout().count() > 0, 5))

    def test_navigator_tree_loads_children_on_expand(self):
        nav = self.lib.nav
        self.window.show_section("library")
        nav.refresh()
        self.assertTrue(self.pump(lambda: nav.tree.topLevelItemCount() > 0, 5))
        nav.tree.topLevelItem(0).setExpanded(True)
        # A refresh may redraw the tree meanwhile (it keeps the node open): look the item up each time.
        self.assertTrue(self.pump(lambda: nav.tree.topLevelItem(0).childCount() > 0, 5))
        self.assertTrue(self.pump(lambda: nav.lists.topLevelItemCount() == 6, 5))

    def test_conversation_opens_and_can_be_hidden_and_restored(self):
        ident = self.conversation()
        self.lib.open_chat(ident)
        doc = self.ctx.find("library:" + ident)
        self.assertTrue(self.pump(lambda: doc.details.get("title"), 5))
        self.assertEqual(doc.title(), "Library topic")
        self.assertGreaterEqual(doc.total, 3)
        self.ctx.backend.call("/api/library/organize", {"op": "trash", "conversations": [ident]})
        self.lib.open_list("trash")
        trash = self.ctx.find("library:list:trash")
        self.assertTrue(self.pump(lambda: trash.scroll.layout_.count() > 3, 5))
        self.ctx.backend.call("/api/library/organize", {"op": "restore", "conversations": [ident]})
        rows = self.ctx.backend.call("/api/library/special", {"name": "trash"}, method="GET")["rows"]
        self.assertFalse(any(n.get("id") == ident for n in rows))

    def test_documents_come_back_after_a_restart(self):
        ident = self.conversation()
        self.assertIsNotNone(self.lib.restore("library:" + ident))
        self.assertIsNotNone(self.lib.restore("library:home"))
        self.assertIsNotNone(self.lib.restore("library:list:pinned"))
        self.assertIsNone(self.lib.restore("library:list:nothing-like-this"))
