"""Projects across sources, local organization, undo and the two tree views (§2, §5; A08–A12)."""
from dataclasses import dataclass, field
import os

from test_library_store import Base
from tablerond import library_organize as org, library_projects as projects, library_sync, library_tree as tree
from tablerond.library_sources import (Discovery, SourceChat, SourceMessage, SourceProject, SourceRelation,
                                       SourceRoot, capabilities)


@dataclass
class Fake:
    connector: str
    profile_ns: str
    projects: list = field(default_factory=list)
    chats: list = field(default_factory=list)
    relations: list = field(default_factory=list)

    def probe(self):
        return {"capabilities": capabilities(list=True)}

    def discover(self, cancel=None):
        return Discovery(list(self.projects), list(self.chats), list(self.relations))

    def read(self, chat, cancel=None):
        yield SourceMessage("m1", 0, f"text of {chat.native_id}", author="owner", role="user")


def root(path):
    return SourceRoot(str(path), os.path.normcase(str(path)))


class Organize(Base):
    def setUp(self):
        super().setUp()
        self.lib = self.open()
        self.work = self.root / "work"
        self.work.mkdir()

    def sync(self, adapter, retention="index"):
        cid = library_sync.connect(self.lib, adapter, adapter.connector, retention=retention)
        report = library_sync.apply(self.lib, library_sync.preview(self.lib, cid, adapter), adapter, "all")
        self.assertEqual(report["failed"], [])
        return cid

    def conv(self, native):
        with self.lib.read() as conn:
            return conn.execute("SELECT local_id FROM source_objects WHERE kind = 'chat' AND native_id = ?",
                                (native,)).fetchone()[0]

    def scalar(self, sql, *args):
        with self.lib.read() as conn:
            return conn.execute(sql, args).fetchone()[0]

    def test_same_folder_from_two_sources_is_one_project(self):
        codex = Fake("codex", "c1", [SourceProject("p", "work", (root(self.work),))],
                     [SourceChat("a", "p", "Codex chat", last_activity=2)])
        claude = Fake("claude", "k1", [SourceProject("cwd", "work", (root(self.work),))],
                      [SourceChat("b", "cwd", "Claude chat", last_activity=1)])
        self.sync(codex)
        self.sync(claude)
        self.assertEqual(self.scalar("SELECT count(*) FROM projects"), 1)
        self.assertEqual(self.scalar("SELECT count(*) FROM roots"), 1)
        top = tree.roots(self.lib, "project")
        self.assertEqual([(r["title"], r["total"]) for r in top if r["kind"] == "project"], [("work", 2)])
        self.assertEqual(len(tree.roots(self.lib, "source")), 2)

    def test_unverified_folder_and_worktree_are_suggestions(self):
        offline = self.root / "gone" / "proj"
        main = self.root / "main"
        (main / ".git" / "worktrees" / "wt").mkdir(parents=True)
        (main / ".git" / "worktrees" / "wt" / "commondir").write_text("../..", encoding="utf-8")
        wt = self.root / "wt"
        wt.mkdir()
        (wt / ".git").write_text(f"gitdir: {main / '.git' / 'worktrees' / 'wt'}", encoding="utf-8")
        a = Fake("codex", "c1", [SourceProject("x", "proj", (root(offline),)), SourceProject("m", "main", (root(main),))],
                 [SourceChat("a", "x", "A"), SourceChat("m1", "m", "Main")])
        b = Fake("claude", "k1", [SourceProject("y", "proj", (root(offline),)), SourceProject("w", "wt", (root(wt),))],
                 [SourceChat("b", "y", "B"), SourceChat("w1", "w", "Worktree")])
        self.sync(a)
        self.sync(b)
        self.assertEqual(self.scalar("SELECT count(*) FROM projects"), 4)  # never merged without identity
        pending = projects.suggestions(self.lib)
        reasons = sorted(s["reason"] for s in pending)
        self.assertEqual(reasons, ["same Git repository in another checkout", "same folder, identity not verified"])
        worktree = next(s for s in pending if "Git" in s["reason"])
        projects.decide(self.lib, worktree["id"], accept=True)
        self.assertEqual(self.scalar("SELECT count(*) FROM projects"), 3)
        self.assertEqual(self.scalar("SELECT count(DISTINCT project_id) FROM conversations WHERE id IN (?, ?)",
                                     self.conv("m1"), self.conv("w1")), 1)
        org.undo(self.lib)
        self.assertEqual(self.scalar("SELECT count(*) FROM projects"), 4)
        self.assertEqual(self.scalar("SELECT count(DISTINCT project_id) FROM conversations WHERE id IN (?, ?)",
                                     self.conv("m1"), self.conv("w1")), 2)
        self.assertEqual(self.scalar("SELECT status FROM project_suggestions WHERE id = ?", worktree["id"]), "pending")

    def test_owner_mapping_wins_and_survives_refresh(self):
        a = Fake("codex", "c1", [SourceProject("p", "alpha", (root(self.work / "a"),))], [SourceChat("a", "p", "A")])
        b = Fake("claude", "k1", [SourceProject("q", "beta", (root(self.work / "b"),))], [SourceChat("b", "q", "B")])
        self.sync(a)
        self.sync(b)
        target = self.scalar("SELECT project_id FROM conversations WHERE id = ?", self.conv("a"))
        source = self.scalar("SELECT id FROM source_objects WHERE kind = 'project' AND native_id = 'q'")
        projects.map_source_project(self.lib, source, target)
        self.assertEqual(self.scalar("SELECT project_id FROM conversations WHERE id = ?", self.conv("b")), target)
        b.chats.append(SourceChat("b2", "q", "B2"))
        self.sync(b)
        self.assertEqual(self.scalar("SELECT project_id FROM conversations WHERE id = ?", self.conv("b2")), target)

    def test_local_layout_survives_refresh_and_resets(self):
        src = Fake("codex", "c1", [SourceProject("p", "proj", (root(self.work),))],
                   [SourceChat("a", "p", "Original", section=("Design",)), SourceChat("b", "p", "Other")])
        self.sync(src)
        project = self.scalar("SELECT id FROM projects")
        a = self.conv("a")
        folder = org.create_folder(self.lib, "Storage", project)
        org.move(self.lib, [("conversation", a)], project, folder)
        org.rename(self.lib, "conversation", a, "Mine")
        src.chats[0] = SourceChat("a", "p", "Renamed at source", section=("Design",), revision="2")
        self.sync(src)
        row = tree.children(self.lib, "project", f"folder:{folder}")["rows"][0]
        self.assertEqual((row["id"], row["title"]), (a, "Mine"))
        info = tree.details(self.lib, a)
        self.assertEqual((info["original_title"], info["original_section"]), ("Renamed at source", ["Design"]))
        source_rows = tree.children(self.lib, "source", tree.locate(self.lib, "source", a)[-2])["rows"]
        self.assertIn("Renamed at source", [r["title"] for r in source_rows])
        org.reset_layout(self.lib, project)
        design = next(r for r in tree.children(self.lib, "project", f"project:{project}")["rows"]
                      if r["title"] == "Design")
        self.assertEqual([r["id"] for r in tree.children(self.lib, "project", design["node"])["rows"]], [a])
        org.undo(self.lib)  # undo the reset: back in Storage, local name again
        self.assertEqual(tree.children(self.lib, "project", f"folder:{folder}")["rows"][0]["title"], "Mine")

    def test_lineage_nesting_and_manual_placement(self):
        src = Fake("claude", "k1", [SourceProject("p", "proj", (root(self.work),))],
                   [SourceChat("parent", "p", "Parent"), SourceChat("agent", "p", "Agent", kind="agent", scope="parent"),
                    SourceChat("fork", "p", "Fork")],
                   [SourceRelation("agent_of", "agent", "parent", chat_scope="parent"),
                    SourceRelation("fork_of", "fork", "parent")])
        self.sync(src)
        project = self.scalar("SELECT id FROM projects")
        parent, agent = self.conv("parent"), self.conv("agent")
        top = tree.children(self.lib, "project", f"project:{project}")
        self.assertEqual([r["id"] for r in top["rows"]], [parent])
        self.assertEqual(top["rows"][0]["children"], 2)
        nested = tree.children(self.lib, "project", f"chat:{parent}")["rows"]
        self.assertEqual(sorted(r["relation"] for r in nested), ["agent_of", "fork_of"])
        self.assertEqual(tree.locate(self.lib, "project", agent), [f"project:{project}", f"chat:{parent}", f"chat:{agent}"])
        folder = org.create_folder(self.lib, "Agents", project)
        org.move(self.lib, [("conversation", agent)], project, folder)
        self.assertEqual(tree.locate(self.lib, "project", agent), [f"project:{project}", f"folder:{folder}", f"chat:{agent}"])
        # By source keeps the recorded structure regardless of the local move.
        self.assertEqual(tree.locate(self.lib, "source", agent)[-2:], [f"chat:{parent}", f"chat:{agent}"])

    def test_cycles_are_unresolved_and_need_attention(self):
        src = Fake("codex", "c1", [SourceProject("p", "proj", (root(self.work),))],
                   [SourceChat("x", "p", "X"), SourceChat("y", "p", "Y")],
                   [SourceRelation("fork_of", "x", "y"), SourceRelation("fork_of", "y", "x")])
        self.sync(src)
        self.assertEqual(self.scalar("SELECT count(*) FROM relations WHERE status = 'unresolved'"), 1)
        self.assertEqual(tree.special(self.lib, "attention")["total"], 1)
        project = self.scalar("SELECT id FROM projects")
        self.assertEqual(tree.children(self.lib, "project", f"project:{project}")["total"], 1)
        with self.assertRaises(ValueError):
            org.link(self.lib, self.conv("y"), self.conv("x"), "continued_from")

    def test_deep_nesting_without_limit(self):
        src = Fake("codex", "c1", [SourceProject("p", "proj", (root(self.work),))], [SourceChat("a", "p", "A")])
        self.sync(src)
        project = self.scalar("SELECT id FROM projects")
        parent = None
        for depth in range(300):
            parent = org.create_folder(self.lib, f"Level {depth}", project, parent)
        org.move(self.lib, [("conversation", self.conv("a"))], project, parent)
        path = tree.locate(self.lib, "project", self.conv("a"))
        self.assertEqual(len(path), 302)
        top = tree.children(self.lib, "project", f"project:{project}")["rows"][0]
        self.assertEqual((top["direct"], top["total"]), (0, 1))
        first = path[1].partition(":")[2]
        with self.assertRaises(ValueError):
            org.move(self.lib, [("folder", first)], project, parent)

    def test_trash_lift_restore_and_empty(self):
        src = Fake("codex", "c1", [SourceProject("p", "proj", (root(self.work),))],
                   [SourceChat("a", "p", "A"), SourceChat("b", "p", "B")])
        self.sync(src)
        project = self.scalar("SELECT id FROM projects")
        outer = org.create_folder(self.lib, "Outer", project)
        inner = org.create_folder(self.lib, "Inner", project, outer)
        a, b = self.conv("a"), self.conv("b")
        org.move(self.lib, [("conversation", a)], project, inner)
        org.move(self.lib, [("conversation", b)], project, outer)
        org.remove_folder(self.lib, outer, "lift")
        titles = {r["title"] for r in tree.children(self.lib, "project", f"project:{project}")["rows"]}
        self.assertEqual(titles, {"Inner", "B"})
        org.remove_folder(self.lib, inner, "trash")
        self.assertEqual(tree.special(self.lib, "trash")["total"], 1)
        org.restore(self.lib, folders=[inner])
        self.assertEqual(tree.special(self.lib, "trash")["total"], 0)
        org.trash(self.lib, conversations=[a])
        self.assertEqual(org.empty_trash(self.lib)["conversations"], 1)
        self.sync(src)  # the suppressed source key does not come back
        self.assertEqual(self.scalar("SELECT count(*) FROM conversations"), 1)

    def test_pin_archive_lists_and_details(self):
        src = Fake("codex", "c1", [SourceProject("p", "proj", (root(self.work),))],
                   [SourceChat("a", "p", "A", archived=True, last_activity=5, details={"branch": "main", "gaps": 2}),
                    SourceChat("b", "p", "B", last_activity=9), SourceChat("u", None, "Loose")])
        self.sync(src, retention="snapshot")
        a, b = self.conv("a"), self.conv("b")
        org.set_flag(self.lib, "conversation", [b], "pinned", True)
        org.set_flag(self.lib, "conversation", [b], "archived", True)
        self.assertEqual(tree.special(self.lib, "pinned")["rows"][0]["id"], b)
        archived = tree.special(self.lib, "archived")["rows"]
        self.assertEqual({(r["id"], r["archived"], r["source_archived"]) for r in archived},
                         {(a, False, True), (b, True, False)})
        self.assertEqual(tree.special(self.lib, "unassigned")["total"], 1)
        self.assertEqual(tree.counts(self.lib)["recent"], 2)
        info = tree.details(self.lib, a)
        self.assertEqual((info["branch"], info["omissions"], info["roots"][0]["online"]), ("main", {"gaps": 2}, True))
        self.assertIsNotNone(info["last_refresh"])

    def test_remap_portable_root(self):
        old = self.root / "E" / "proj"
        old.mkdir(parents=True)
        src = Fake("codex", "c1", [SourceProject("p", "proj", (root(old),))], [SourceChat("a", "p", "A")])
        self.sync(src)
        new = self.root / "F" / "proj"
        new.parent.mkdir()
        old.rename(new)
        self.assertEqual(projects.revalidate(self.lib)["offline"], 1)
        plan = projects.remap_preview(self.lib, str(self.root / "E"), str(self.root / "F"))
        self.assertEqual((plan["count"], plan["exceptions"]), (1, []))
        self.assertEqual(projects.remap_apply(self.lib, plan), 1)
        self.assertEqual(self.scalar("SELECT online FROM roots"), 1)
        self.assertEqual(self.scalar("SELECT display_path FROM roots"), str(new))
