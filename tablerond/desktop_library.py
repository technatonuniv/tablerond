"""The Library in the desktop window: the tree of projects or sources and the lists (recent, pinned, …) in the
navigator; the home page (search, sources, suggestions, link review) and every conversation as documents.
Same routes and payloads as web/library.js; the dialogs live in desktop_library_dialogs."""
from __future__ import annotations

import html

from PySide6.QtCore import QDateTime, QLocale, Qt, QTimer
from PySide6.QtWidgets import (QAbstractItemView, QLineEdit, QMenu, QPlainTextEdit, QTreeWidget, QTreeWidgetItem,
                               QTreeWidgetItemIterator, QVBoxLayout, QWidget)

from .desktop_library_dialogs import (connect_dialog, continue_dialog, export_dialog, lib, move_dialog,
                                      open_in_dialog, restore_dialog, run_job, sync_preview)
from .desktop_participants import component_offer
from .desktop_widgets import (Context, Document, Fold, MarkdownView, Scroll, Section, ask_text, button, card, checkbox,
                              column, combo, confirm, heading, label, mono_font, plain_tip, row)


LISTS = ("recent", "pinned", "unassigned", "attention", "archived", "trash")


def lib_date(ctx: Context, ts) -> str:
    if not ts:
        return "—"
    return QLocale(ctx.text.lang.replace("-", "_")).toString(QDateTime.fromSecsSinceEpoch(int(ts)),
                                                             QLocale.FormatType.ShortFormat)


def marked(text: str, spans) -> QWidget:
    """Text with the matched ranges in bold; the text is escaped before any tag is added."""
    out, at = [], 0
    for a, b in sorted(spans or []):
        if a < at:
            continue
        out.append(html.escape(text[at:a]))
        out.append("<b><u>" + html.escape(text[a:b]) + "</u></b>")
        at = b
    out.append(html.escape(text[at:]))
    widget = label("")
    widget.setTextFormat(Qt.TextFormat.RichText)
    widget.setText("".join(out))
    return widget


class LibrarySection(Section):
    key = "library"
    icon_name = "library"

    def __init__(self, ctx: Context):
        super().__init__(ctx)
        self.view = "project"
        self.nav: LibraryNavigator | None = None

    def title(self) -> str:
        return self.ctx.lt("library")

    def navigator(self) -> QWidget:
        self.nav = LibraryNavigator(self)
        return self.nav

    def welcome_actions(self) -> list:
        return [(self.ctx.lt("library"), "library", self.open_home)]

    def open_home(self) -> "LibraryHome":
        doc = self.ctx.find("library:home") or LibraryHome(self)
        self.ctx.open(doc)
        return doc

    def search(self, text: str) -> None:
        home = self.open_home()
        home.query.setText(text)
        home.run()

    def open_chat(self, ident: str, focus: str | None = None) -> None:
        doc = self.ctx.find("library:" + ident)
        if doc is None:
            doc = LibraryChat(self, ident, focus)
        elif focus:
            doc.load(focus)
        self.ctx.open(doc)

    def open_list(self, name: str) -> None:
        self.ctx.open(self.ctx.find("library:list:" + name) or LibraryList(self, name))

    def refresh(self) -> None:
        """After a change: the navigator and every open library document reload."""
        if self.nav:
            self.nav.refresh()
        for doc in self.ctx.window.documents.all() if self.ctx.window else []:
            if doc.key.startswith("library:") and hasattr(doc, "reload"):
                doc.reload()

    def restore(self, key: str):
        if key == "library:home":
            return LibraryHome(self)
        if key.startswith("library:list:"):
            return LibraryList(self, key[13:]) if key[13:] in LISTS else None
        if key.startswith("library:") and len(key) > 8:
            return LibraryChat(self, key[8:])
        return None

    def menu_actions(self) -> list:
        from PySide6.QtGui import QAction
        ctx = self.ctx
        actions = []
        for text, handler in ((ctx.lt("connect"), lambda: connect_dialog(ctx, ctx.window, self.refresh)),
                              (ctx.lt("restore"), lambda: restore_dialog(ctx, ctx.window, self.refresh))):
            action = QAction(text, ctx.window)
            action.triggered.connect(handler)
            actions.append(action)
        return actions


# --- navigator ---------------------------------------------------------------------------------------------------

class LibraryNavigator(QWidget):
    def __init__(self, section: LibrarySection):
        super().__init__()
        self.section = section
        ctx = self.ctx = section.ctx
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(button(ctx.lt("library"), section.open_home, icon_name="library", primary=True))
        self.views = combo([("project", ctx.lt("byProject")), ("source", ctx.lt("bySource"))], section.view,
                           self.set_view)
        layout.addWidget(self.views)
        self.lists = QTreeWidget()
        self.lists.setHeaderHidden(True)
        self.lists.setColumnCount(2)
        self.lists.setRootIsDecorated(False)
        self.lists.itemClicked.connect(lambda item, _c: section.open_list(item.data(0, Qt.ItemDataRole.UserRole)))
        layout.addWidget(self.lists)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(2)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tree.itemExpanded.connect(self.expand)
        self.tree.itemClicked.connect(self.click)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.menu)
        layout.addWidget(self.tree, 1)
        self.open: set[str] = set()
        self.refresh()

    def showEvent(self, event):  # noqa: N802 (Qt name)
        # The library has no change signal of its own: what other windows or jobs changed shows up on return.
        super().showEvent(event)
        if getattr(self, "_shown", False):
            self.refresh()
        self._shown = True

    def set_view(self, view: str) -> None:
        self.section.view = view
        self.refresh()

    def refresh(self) -> None:
        lib(self.ctx, "status", {}, self.render_lists, lambda e: None, owner=self, get=True)
        lib(self.ctx, "tree", {"view": self.section.view}, self.render_tree, owner=self, get=True)

    def render_lists(self, status: dict) -> None:
        self.lists.clear()
        counts = status.get("counts") or {}
        for name in LISTS:
            item = QTreeWidgetItem([self.ctx.lt(name), str(counts[name]) if counts.get(name) is not None else ""])
            item.setData(0, Qt.ItemDataRole.UserRole, name)
            self.lists.addTopLevelItem(item)
        self.lists.resizeColumnToContents(1)
        self.lists.setFixedHeight(self.lists.sizeHintForRow(0) * len(LISTS) + 2 * self.lists.frameWidth() + 2)
        self.lists.header().setStretchLastSection(False)
        self.lists.header().setSectionResizeMode(0, self.lists.header().ResizeMode.Stretch)

    def node_item(self, node: dict) -> QTreeWidgetItem:
        ctx = self.ctx
        title = ctx.lt(node["id"]) if node.get("kind") == "list" else (node.get("title") or "—")
        count = node.get("total") if node.get("total") is not None else (None if node.get("kind") == "chat" else
                                                                         node.get("direct"))
        item = QTreeWidgetItem([title + (f"  · {node['origin']}" if node.get("kind") == "chat" and node.get("origin")
                                         else ""), "" if count is None else str(count)])
        item.setData(0, Qt.ItemDataRole.UserRole, node)
        item.setToolTip(0, plain_tip(title))
        if node.get("kind") != "chat" or node.get("children"):
            item.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator)
        if node.get("kind") != "chat":
            font = item.font(0)
            font.setBold(node.get("kind") in ("project", "connection"))
            item.setFont(0, font)
        return item

    def render_tree(self, result: dict) -> None:
        self.tree.clear()
        for node in result.get("nodes") or []:
            if node.get("kind") == "list":
                continue  # the lists above already show them
            item = self.node_item(node)
            self.tree.addTopLevelItem(item)
            if node.get("node") in self.open:
                item.setExpanded(True)
        self.tree.resizeColumnToContents(1)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, self.tree.header().ResizeMode.Stretch)

    def expand(self, item: QTreeWidgetItem, offset: int = 0) -> None:
        node = item.data(0, Qt.ItemDataRole.UserRole)
        if not isinstance(node, dict) or not node.get("node"):
            return
        self.open.add(node["node"])
        if offset == 0 and item.childCount() and item.child(0).data(0, Qt.ItemDataRole.UserRole) != "…":
            return  # already loaded

        ident = node["node"]

        def loaded(r):
            # The reply may come after a refresh redrew the tree and deleted `item`; never touch a kept
            # reference then. Find the node's current item; a redrawn tree reopens open nodes by itself.
            item = self.find_item(ident)
            if item is None:
                return
            if offset == 0:
                item.takeChildren()
            else:
                last = item.child(item.childCount() - 1)
                if last and last.data(0, Qt.ItemDataRole.UserRole) == "more":
                    item.removeChild(last)
            for child in r.get("rows") or []:
                sub = self.node_item(child)
                item.addChild(sub)
            shown = r.get("offset", 0) + len(r.get("rows") or [])
            if shown < r.get("total", 0):
                more = QTreeWidgetItem([self.ctx.lt("more"), ""])
                more.setData(0, Qt.ItemDataRole.UserRole, "more")
                more.setData(1, Qt.ItemDataRole.UserRole, shown)
                item.addChild(more)
        lib(self.ctx, "tree", {"view": self.section.view, "node": node["node"], "offset": offset}, loaded, owner=self,
            get=True)

    def find_item(self, ident: str) -> QTreeWidgetItem | None:
        found = QTreeWidgetItemIterator(self.tree)
        while found.value():
            node = found.value().data(0, Qt.ItemDataRole.UserRole)
            if isinstance(node, dict) and node.get("node") == ident:
                return found.value()
            found += 1
        return None

    def click(self, item: QTreeWidgetItem, _column: int) -> None:
        node = item.data(0, Qt.ItemDataRole.UserRole)
        if node == "more":
            self.expand(item.parent(), int(item.data(1, Qt.ItemDataRole.UserRole)))
            return
        if isinstance(node, dict) and node.get("kind") == "chat":
            self.section.open_chat(node["id"])
        elif isinstance(node, dict):
            item.setExpanded(not item.isExpanded())
            if not item.isExpanded():
                self.open.discard(node.get("node"))

    def menu(self, point) -> None:
        item = self.tree.itemAt(point)
        node = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        if not isinstance(node, dict):
            return
        ctx = self.ctx
        menu = QMenu(self)
        scope = {"project": {"projects": [node["id"]]}, "folder": {"folders": [node["id"]]},
                 "connection": {"connections": [node["id"]]}, "chat": {"conversations": [node["id"]]}}.get(node["kind"])
        if scope:
            menu.addAction(ctx.lt("exportThis"), lambda: export_dialog(ctx, self, scope))
        if node["kind"] in ("project", "folder"):
            menu.addAction(ctx.lt("newFolder"), lambda: self.new_folder(node))
        if node["kind"] == "chat":
            menu.addAction(ctx.lt("continueHere"), lambda: continue_dialog(ctx, self, {"conversations": [node["id"]]}))
            menu.addAction(ctx.lt("openIn"), lambda: open_in_dialog(ctx, self, [node["id"]]))
        if not menu.isEmpty():
            menu.exec(self.tree.viewport().mapToGlobal(point))

    def new_folder(self, node: dict) -> None:
        name = ask_text(self, self.ctx.lt("newFolder"), self.ctx.lt("folderName"), ok=self.ctx.lt("save"))
        if not name:
            return
        body = {"op": "folder", "name": name, "project": node["id"]} if node["kind"] == "project" else \
            {"op": "folder", "name": name, "parent": node["id"]}
        self.open.add(node["node"])
        lib(self.ctx, "organize", body, lambda r: self.refresh())


# --- documents --------------------------------------------------------------------------------------------------

class LibraryDoc(Document):
    def __init__(self, section: LibrarySection, key: str):
        super().__init__(section.ctx, key)
        self.section = section
        self.scroll = Scroll(self, margins=16)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.scroll)

    def icon_name(self) -> str:
        return "library"


class LibraryHome(LibraryDoc):
    """Search first, then what needs a decision (suggestions, links), then the sources and their actions."""

    def __init__(self, section: LibrarySection):
        super().__init__(section, "library:home")
        ctx = self.ctx
        self.status: dict = {}
        self.query = QLineEdit()
        self.query.setPlaceholderText(ctx.lt("search"))
        self.query.setClearButtonEnabled(True)
        self.query.returnPressed.connect(self.run)
        self.mode = combo([("hybrid", ctx.lt("hybrid")), ("exact", ctx.lt("exact")), ("meaning", ctx.lt("meaning"))],
                          "exact")
        self.results = column(spacing=6)
        self.offer = column(spacing=4)
        self.jobs = label("", muted=True)
        self.watch = QTimer(self)
        self.watch.setInterval(1500)
        self.watch.timeout.connect(self.watch_jobs)
        self.mode.currentIndexChanged.connect(lambda _: self.show_offer())
        self.reload()

    def title(self) -> str:
        return self.ctx.lt("library")

    def activated(self) -> None:
        self.query.setFocus()

    def reload(self) -> None:
        lib(self.ctx, "status", {}, self.render, owner=self, get=True)

    def watch_jobs(self) -> None:
        def seen(status):
            running = [j for j in (status.get("jobs") or {}).values() if j.get("state") == "running"]
            self.jobs.setText(" · ".join(self.job_text(j.get("kind")) for j in running))
            if not running:
                self.watch.stop()
                self.section.refresh()
        lib(self.ctx, "status", {}, seen, lambda e: None, owner=self, get=True)

    def job_text(self, kind) -> str:
        return self.ctx.lt({"index": "indexing", "sync": "syncing", "export": "exporting"}.get(kind or "", "running"))

    def show_offer(self) -> None:
        layout = self.offer.layout()
        while layout.count():
            widget = layout.takeAt(0).widget()
            if widget:
                widget.deleteLater()
        if not self.status.get("semantic") and self.mode.currentData() != "exact":
            layout.addWidget(label(self.ctx.lt("meaningMissing"), muted=True))

            def installed(_):
                self.status["semantic"] = True
                self.mode.setCurrentIndex(self.mode.findData("hybrid"))
                self.show_offer()
            layout.addWidget(component_offer(self.ctx, "semantic", "needSemantic", self, installed))

    def render(self, status: dict) -> None:
        ctx = self.ctx
        first = not self.status
        self.status = status
        if first and status.get("semantic"):
            self.mode.setCurrentIndex(self.mode.findData("hybrid"))
        # Reparent the persistent widgets before the scroll area clears its content.
        for widget in (self.query, self.mode, self.results, self.offer, self.jobs):
            widget.setParent(None)
        self.scroll.clear()
        self.scroll.add(heading(ctx.lt("library"), 1))
        self.scroll.add(label(ctx.lt("lead"), muted=True))
        self.scroll.add(row(self.query, self.mode, button(ctx.lt("find"), self.run, icon_name="search", primary=True),
                            stretch=False))
        self.scroll.add(self.offer)
        running = [j for j in (status.get("jobs") or {}).values() if j.get("state") == "running"]
        self.jobs.setText(" · ".join(self.job_text(j.get("kind")) for j in running))
        if running:
            self.watch.start()
        self.scroll.add(self.jobs)
        self.scroll.add(self.results)
        self.show_offer()
        if status.get("suggestions"):
            lib(ctx, "suggestions", {}, self.suggestions, owner=self, get=True)
        if status.get("review"):
            lib(ctx, "review", {}, self.links, owner=self, get=True)
        self.extras = column(spacing=6)
        self.scroll.add(self.extras)
        self.scroll.add(heading(ctx.lt("connections"), 2))
        for c in status.get("connections") or []:
            self.scroll.add(self.connection(c))
        refresh = self.section.refresh
        self.scroll.add(row(button(ctx.lt("connect"), lambda: connect_dialog(ctx, self, refresh), icon_name="plus",
                                   primary=True),
                            button(ctx.lt("restore"), lambda: restore_dialog(ctx, self, refresh)),
                            button(ctx.lt("exportAll"), lambda: export_dialog(ctx, self, {"library": True}))
                            if status.get("connections") else None,
                            button(ctx.lt("indexNow"), lambda: lib(ctx, "index", {}, lambda r: (
                                ctx.toast(ctx.lt("indexStarted")), self.watch.start())))))
        settings = ctx.window.open_settings if ctx.window else None
        if settings:
            self.scroll.add(row(button(ctx.dt("lib.components"), lambda: settings("components"), icon_name="gear")))
        self.scroll.finish()

    def connection(self, c: dict) -> QWidget:
        ctx = self.ctx
        live = c.get("state") == "connected" and c.get("connector") != "archive"
        parts = [row(label(c.get("label") or "", wrap=False, bold=True), label(c.get("connector") or "", wrap=False,
                                                                                 muted=True),
                     label(ctx.lt(c.get("state") or ""), wrap=False, muted=True))]
        if live and c.get("retention") == "index":
            def toggled(on, ident=c["id"]):
                lib(ctx, "text-index", {"connection": ident, "enabled": on},
                    lambda r: ctx.toast(ctx.lt("indexStarted")) if on else None)
            parts.append(checkbox(ctx.lt("textIndex"), bool(c.get("text_index")), toggled))
        refresh = self.section.refresh
        if live:
            def refresh_now(ident=c["id"]):
                lib(ctx, "refresh", {"connection": ident}, lambda started: run_job(
                    ctx, self, started, lambda r: (ctx.toast(f"{ctx.lt('done')}: +{r.get('added', 0)} · "
                                                             f"{r.get('updated', 0)}"), refresh())))

            def disconnect(ident=c["id"], name=c.get("label")):
                if confirm(self, ctx.lt("disconnectAsk", name=name), ok=ctx.lt("disconnect"), danger=True):
                    lib(ctx, "disconnect", {"connection": ident}, lambda r: refresh())
            parts.append(row(button(ctx.lt("previewSync"), lambda i=c["id"]: sync_preview(ctx, self, i, refresh),
                                    primary=True),
                             button(ctx.lt("refresh"), refresh_now, icon_name="refresh"),
                             button(ctx.lt("exportThis"), lambda i=c["id"]: export_dialog(ctx, self,
                                                                                         {"connections": [i]})),
                             button(ctx.lt("disconnect"), disconnect, danger=True)))
        elif c.get("connector") != "archive":
            parts.append(row(button(ctx.lt("reconnect"), lambda i=c["id"]: lib(
                ctx, "reconnect", {"connection": i}, lambda r: sync_preview(ctx, self, i, refresh)), primary=True)))
        return card(*parts)

    def suggestions(self, result: dict) -> None:
        ctx = self.ctx

        def show(roots):
            names = {n["id"]: n.get("title") for n in roots.get("nodes") or [] if n.get("kind") == "project"}
            layout = self.extras.layout()
            layout.addWidget(heading(ctx.lt("suggestions"), 2))
            for s in result.get("suggestions") or []:
                decide = lambda accept, i=s["id"]: lib(ctx, "projects", {"op": "decide", "id": i, "accept": accept},  # noqa: E731
                                                       lambda r: self.section.refresh())
                layout.addWidget(card(label(ctx.lt("sameProject", a=names.get(s["project"], s["project"]),
                                                   b=names.get(s["candidate"], s["candidate"]), why=s.get("reason"))),
                                      row(button(ctx.lt("accept"), lambda d=decide: d(True), primary=True),
                                          button(ctx.lt("decline"), lambda d=decide: d(False)))))
        lib(ctx, "tree", {"view": "project"}, show, owner=self, get=True)

    def links(self, result: dict) -> None:
        ctx = self.ctx
        layout = self.extras.layout()
        layout.addWidget(heading(ctx.lt("reviewLinks"), 2))
        for e in (result.get("queue") or [])[:20]:
            parts = [label(e.get("type") or "", bold=True)]
            if e.get("rationale"):
                parts.append(label(e["rationale"]))
            for ev in (e.get("evidence") or [])[:3]:
                parts.append(label("“" + (ev.get("quote") or "") + "”", muted=True))
            parts.append(row(*[button(ctx.lt(text), lambda a=action, i=e["id"]: lib(
                ctx, "review", {"edge": i, "action": a}, lambda r: self.section.refresh()), primary=action == "accept")
                for action, text in (("accept", "accept"), ("reject", "decline"), ("defer", "later"))]))
            layout.addWidget(card(*parts))

    def run(self) -> None:
        ctx = self.ctx
        text = self.query.text().strip()
        if not text:
            return
        mode = self.mode.currentData()

        def show(r):
            layout = self.results.layout()
            while layout.count():
                widget = layout.takeAt(0).widget()
                if widget:
                    widget.deleteLater()
            for note in r.get("notes") or []:
                layout.addWidget(label(ctx.lt(note), muted=True))
            hits = r.get("results") or []
            for hit in hits:
                title = button((hit.get("title") or "—") + "  · " + str(hit.get("origin") or ""), None)
                title.setFlat(True)
                title.setStyleSheet("text-align: left; font-weight: 600;")
                title.clicked.connect(lambda _=False, h=hit: self.section.open_chat(h["conversation"], h.get("message")))
                body = label(ctx.lt("titleOnly"), muted=True) if hit.get("kind") == "title" else \
                    marked(hit.get("excerpt") or "", hit.get("highlights") or [])
                layout.addWidget(card(title, body))
            if not hits:
                layout.addWidget(label(ctx.lt("noHits"), muted=True))
            skipped = [c.get("label") for c in r.get("coverage") or [] if c.get("skipped")]
            if skipped:
                layout.addWidget(label(ctx.lt("notCovered") + " " + ", ".join(str(s) for s in skipped), muted=True))
            if hits:
                layout.addWidget(row(button(ctx.lt("exportResults"), lambda: export_dialog(
                    ctx, self, {"search": {"query": text, "mode": mode}}))))
        lib(ctx, "search", {"q": text, "mode": mode}, show, owner=self, get=True)


class LibraryList(LibraryDoc):
    def __init__(self, section: LibrarySection, name: str):
        super().__init__(section, "library:list:" + name)
        self.name = name
        self.reload()

    def title(self) -> str:
        return self.ctx.lt(self.name)

    def reload(self) -> None:
        lib(self.ctx, "special", {"name": self.name}, self.render, owner=self, get=True)

    def render(self, r: dict) -> None:
        ctx = self.ctx
        self.scroll.clear()
        self.scroll.add(heading(ctx.lt(self.name), 1))
        rows = r.get("rows") or []
        ids = [n["id"] for n in rows if n.get("kind") == "chat"]
        refresh = self.section.refresh
        if self.name == "trash" and rows:
            def empty():
                if confirm(self, ctx.lt("emptyAsk", n=r.get("total") if r.get("total") is not None else len(ids)),
                           ok=ctx.lt("emptyTrash"), danger=True):
                    lib(ctx, "organize", {"op": "empty-trash"}, lambda _: refresh())
            self.scroll.add(row(button(ctx.lt("restoreAll"), lambda: lib(ctx, "organize", {
                "op": "restore", "conversations": ids}, lambda _: refresh())),
                button(ctx.lt("emptyTrash"), empty, danger=True)))
        if not rows:
            self.scroll.add(label(ctx.lt("empty"), muted=True))
        for node in rows:
            title = node.get("title") or (ctx.lt(node["id"]) if node.get("kind") == "list" else "—")
            open_button = button(title + (f"  · {node['origin']}" if node.get("origin") else ""), None)
            open_button.setFlat(True)
            open_button.setStyleSheet("text-align: left;")
            if node.get("kind") == "chat":
                open_button.clicked.connect(lambda _=False, i=node["id"]: self.section.open_chat(i))
            parts = [open_button, "stretch"]
            if self.name == "trash" and node.get("kind") == "chat":
                parts.append(button(ctx.lt("restoreItem"), lambda i=node["id"]: lib(
                    ctx, "organize", {"op": "restore", "conversations": [i]}, lambda _: refresh())))
            self.scroll.add(row(*parts))
        self.scroll.finish()


class LibraryChat(LibraryDoc):
    """One conversation: the everyday actions first (continue, open in, export), the rest under More."""

    def __init__(self, section: LibrarySection, ident: str, focus: str | None = None):
        super().__init__(section, "library:" + ident)
        self.ident = ident
        self.details: dict = {}
        self.first = self.last = self.total = 0
        self.load(focus)

    def title(self) -> str:
        return self.details.get("title") or "—"

    def reload(self) -> None:
        self.load()

    def load(self, focus: str | None = None) -> None:
        query = {"id": self.ident, "view": self.section.view}
        if focus:
            query["message"] = focus
        lib(self.ctx, "chat", query, lambda r: self.render(r, focus), self.gone, owner=self, get=True)

    def gone(self, error) -> None:
        self.scroll.clear()
        self.scroll.add(label(self.ctx.error_text(error)))
        self.scroll.finish()

    def message(self, m: dict) -> QWidget:
        ctx = self.ctx
        head = label((m.get("author") or m.get("role") or "?") + (" · " + lib_date(ctx, m["t"]) if m.get("t") else ""),
                     bold=True, muted=bool(m.get("superseded")))
        if (m.get("kind") or "").startswith("tool"):
            text = QPlainTextEdit(m.get("text") or "")
            text.setReadOnly(True)
            text.setFont(mono_font())
            text.setMaximumHeight(240)
            body = Fold(ctx.lt("toolOutput"), text)
        else:
            body = MarkdownView(ctx, m.get("text") or "", fit=True)
        widget = card(head, body)
        widget.setProperty("message", m.get("id") if m.get("id") is not None else m.get("seq"))
        return widget

    def render(self, r: dict, focus: str | None = None) -> None:
        ctx = self.ctx
        d = self.details = r.get("details") or {}
        self.title_changed.emit()
        self.scroll.clear()
        self.scroll.add(heading(d.get("title") or "—", 1))
        self.scroll.add(label(" · ".join(x for x in (d.get("origin"), d.get("availability") and ctx.lt(d["availability"]),
                                                    d.get("retention") and ctx.lt(d["retention"])) if x), muted=True))
        ident = self.ident
        refresh = self.section.refresh

        def flag(name, value):
            lib(ctx, "organize", {"op": "flag", "kind": "conversation", "ids": [ident], "flag": name, "value": value},
                lambda _: refresh())

        def rename():
            name = ask_text(self, ctx.lt("rename"), ctx.lt("rename"), d.get("title") or "", ok=ctx.lt("save"))
            if name is not None:
                lib(ctx, "organize", {"op": "rename", "kind": "conversation", "id": ident, "name": name or None},
                    lambda _: refresh())

        def hide():
            def done(_):
                ctx.window.documents.close(self)
                ctx.toast(ctx.lt("trashed"))
                refresh()
            lib(ctx, "organize", {"op": "trash", "conversations": [ident]}, done)

        def forget():
            if confirm(self, ctx.lt("forgetAsk"), ok=ctx.lt("forget"), danger=True):
                lib(ctx, "organize", {"op": "hide", "id": ident},
                    lambda _: (ctx.window.documents.close(self), refresh()))

        def copy_files():
            def done(rep):
                failed = rep.get("failed") or []
                ctx.toast(f"{ctx.lt('done')}: {len(rep.get('copied') or [])}" + (
                    " · " + ctx.lt("copyFailed", names=", ".join(str(f.get("name") if isinstance(f, dict) else f)
                                                                 for f in failed)) if failed else ""), 8000)
            lib(ctx, "copy", {"op": "files", "id": ident}, done)
        more = button(ctx.dt("lib.more"), None)
        menu = QMenu(more)
        menu.addAction(ctx.lt("rename"), rename)
        menu.addAction(ctx.lt("unpin") if d.get("pinned") else ctx.lt("pin"), lambda: flag("pinned", not d.get("pinned")))
        menu.addAction(ctx.lt("unarchive") if d.get("archived") else ctx.lt("archive"),
                       lambda: flag("archived", not d.get("archived")))
        menu.addAction(ctx.lt("move"), lambda: move_dialog(ctx, self, ident, d, refresh))
        menu.addSeparator()
        if d.get("retention") == "index":
            menu.addAction(ctx.lt("keepCopy"), lambda: lib(ctx, "copy", {"op": "keep", "id": ident, "mode": "snapshot"},
                                                           lambda _: refresh()))
        if d.get("retention") != "mirror":
            menu.addAction(ctx.lt("keepMirror"), lambda: lib(ctx, "copy", {"op": "keep", "id": ident, "mode": "mirror"},
                                                             lambda _: refresh()))
        if d.get("retention") != "index":
            menu.addAction(ctx.lt("copyFiles"), copy_files)
        menu.addSeparator()
        menu.addAction(ctx.lt("hide"), hide)
        if d.get("source"):
            menu.addAction(ctx.lt("forget"), forget)
        more.setMenu(menu)
        self.scroll.add(row(button(ctx.lt("continueHere"), lambda: continue_dialog(ctx, self, {"conversations": [ident]}),
                                   icon_name="chat", primary=True),
                            button(ctx.lt("openIn"), lambda: open_in_dialog(ctx, self, [ident]), icon_name="window"),
                            button(ctx.lt("export"), lambda: export_dialog(ctx, self, {"conversations": [ident]}),
                                   icon_name="down"),
                            more))
        self.scroll.add(self.details_fold(d, r.get("revisions") or []))
        if r.get("problem"):
            self.scroll.add(label(ctx.lt("unreadable") + ". " + ctx.lt(r["problem"])))
        self.total = r.get("total", 0)
        self.first = r.get("offset") or 0
        self.last = self.first + len(r.get("messages") or [])
        self.scroll.add(heading(f"{ctx.lt('messages')} ({self.total})", 2))
        self.list = column(spacing=8)
        if self.first > 0:
            self.earlier = button(ctx.lt("showEarlier"), self.show_earlier)
            self.list.layout().addWidget(self.earlier)
        target = None
        for m in r.get("messages") or []:
            widget = self.message(m)
            self.list.layout().addWidget(widget)
            if focus and m.get("id") == focus:
                target = widget
                widget.setStyleSheet("QFrame { border: 2px solid palette(highlight); }")
        self.scroll.add(self.list)
        if self.total > self.last:
            self.more = button(ctx.lt("more"), self.show_more)
            self.scroll.add(row(self.more))
        self.scroll.finish()
        if target is not None:
            QTimer.singleShot(150, lambda: self.scroll.area.ensureWidgetVisible(target, 0, 200))

    def show_earlier(self) -> None:
        start = max(0, self.first - 200)

        def loaded(prev):
            layout = self.list.layout()
            for i, m in enumerate((prev.get("messages") or [])[:self.first - start]):
                layout.insertWidget(1 + i, self.message(m))
            self.first = start
            if not self.first:
                self.earlier.hide()
        lib(self.ctx, "chat", {"id": self.ident, "offset": start}, loaded, owner=self, get=True)

    def show_more(self) -> None:
        def loaded(nxt):
            for m in nxt.get("messages") or []:
                self.list.layout().addWidget(self.message(m))
            self.last += len(nxt.get("messages") or [])
            if self.last >= nxt.get("total", 0):
                self.more.hide()
        lib(self.ctx, "chat", {"id": self.ident, "offset": self.last}, loaded, owner=self, get=True)

    def details_fold(self, d: dict, revisions: list) -> QWidget:
        ctx = self.ctx
        box = column(spacing=2)
        layout = box.layout()

        def line(key, value):
            if value:
                layout.addWidget(label(f"{ctx.lt(key)}: {value}", selectable=True))
        line("project", (d.get("project") or {}).get("name") or ctx.lt("noProject"))
        line("roots", ", ".join(r.get("path", "") for r in d.get("roots") or []))
        if d.get("source"):
            line("sourceWord", f"{d['source'].get('connection')} · {ctx.lt(d['source'].get('connection_state') or '')}")
        line("created", lib_date(ctx, d.get("created")))
        line("lastActivity", lib_date(ctx, d.get("last_activity")))
        line("model", d.get("model"))
        line("branchWord", d.get("branch"))
        if d.get("last_refresh"):
            line("lastRefresh", lib_date(ctx, d["last_refresh"]))
        if len(revisions) > 1:
            layout.addWidget(label(ctx.lt("versions"), bold=True))
            for i, v in enumerate(revisions):
                text = f"{ctx.lt('version', n=v['revision'])} · {lib_date(ctx, v.get('created'))}" + (
                    " · " + ctx.lt("current") if i == len(revisions) - 1 else "")
                layout.addWidget(row(button(text, lambda rev=v["revision"]: self.show_revision(rev))))
        relations = d.get("relations") or []
        if relations:
            layout.addWidget(label(ctx.lt("related"), bold=True))
            for r in relations:
                link = button(f"{r.get('other_title') or r.get('other')} · {r.get('kind')}", None)
                link.setFlat(True)
                link.clicked.connect(lambda _=False, o=r["other"]: self.section.open_chat(o))
                layout.addWidget(row(link))
        return Fold(ctx.lt("details"), box)

    def show_revision(self, revision: int) -> None:
        def loaded(r):
            layout = self.list.layout()
            while layout.count():
                widget = layout.takeAt(0).widget()
                if widget:
                    widget.deleteLater()
            layout.addWidget(label(self.ctx.lt("version", n=revision), muted=True))
            for m in r.get("messages") or []:
                layout.addWidget(self.message(m))
        lib(self.ctx, "chat", {"id": self.ident, "revision": revision}, loaded, owner=self, get=True)


SECTIONS = (LibrarySection,)
