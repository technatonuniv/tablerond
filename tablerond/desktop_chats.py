"""Chats in the desktop window: the project tree in the navigator, a chat as a document (messages, live replies,
composer with attachments and drafts), and its Details panel (participants, chat options, work mode, export).
Same routes and payloads as the page (web/app.js and web/features.js); the tools live in desktop_chat_tools.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QPlainTextEdit, QScrollArea,
                               QSizePolicy, QSpinBox, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .desktop_chat_tools import (AttachBar, Budget, NewChatDoc, SearchDoc, add_project_dialog, decision_pattern,
                                 export_chat, open_implement, open_tasks, open_verdict, resolve_work,
                                 review_changes, save_bytes, segmented, spent_text)
from .desktop_participants import BUILTIN, ApiRequests, ParticipantsPanel, allow_api, base_of, visible_controls
from .desktop_widgets import (Context, Debounce, Document, Fold, MarkdownView, Scroll, Section, ask_text, button,
                              card, checkbox, column, confirm, copy_text, heading, label, mono_font, row, start_side,
                              tone, tool, when, who, ago)


STATUS_COLORS = {"running": "#2f9e5b", "busy": "#2f9e5b", "paused": "#d08a00", "waiting": "#d08a00",
                 "idle": "#9aa0a6", "error": "#c62828"}


def dot(color: str) -> QIcon:
    pixmap = QPixmap(12, 12)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(color))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(2, 2, 8, 8)
    painter.end()
    return QIcon(pixmap)


def status_text(ctx: Context, status: str, busy) -> str:
    return ctx.t("st_" + status, who=who(ctx, list(busy or []))) if ctx.text.has("ui", "st_" + status) else status


class Drafts(QObject):
    """Unsent text per chat and per new-chat project, saved in the data folder like the page does."""

    def __init__(self, ctx: Context):
        super().__init__()
        self.ctx = ctx
        self.texts: dict[str, str] = {}
        self.dirty: set[str] = set()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.flush)
        try:
            self.texts = dict(ctx.backend.call("/api/drafts", {}, method="GET") or {})
        except Exception:  # missing or unreadable drafts never block the window
            self.texts = {}

    def get(self, key: str) -> str:
        return self.texts.get(key, "")

    def set(self, key: str, text: str) -> None:
        self.texts[key] = text
        self.dirty.add(key)
        if text:
            self.timer.start()
        else:
            self.flush()

    def flush(self) -> None:
        for key in list(self.dirty):
            self.dirty.discard(key)
            self.ctx.call("/api/drafts", {"key": key, "text": self.texts.get(key, "")}, lambda r: None,
                          slot="draft:" + key)


# --- messages ------------------------------------------------------------------------------------------------------

class Attachments(QWidget):
    """Attached files of a message: images as thumbnails, other files as chips that save a copy on request."""

    def __init__(self, ctx: Context, chat_key: str, items: list, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(6)
        for a in items:
            name = a.get("path") or a.get("name") or ""
            if a.get("kind") == "url" or (isinstance(a.get("url"), str) and a["url"].lower().startswith(("http://", "https://"))):
                url = a.get("url") or ""
                chip = button(name, None, icon_name="link", tip=url)
                chip.setFlat(True)

                def open_url(_=False, u=url):
                    from PySide6.QtCore import QUrl
                    from PySide6.QtGui import QDesktopServices
                    if confirm(self, ctx.dt("openLink", url=u)):
                        QDesktopServices.openUrl(QUrl(u))
                chip.clicked.connect(open_url)
                layout.addWidget(chip)
                continue
            query = {"chat": chat_key, "f": a.get("file", "")}
            if a.get("kind") == "image":
                thumb = QLabel("…")
                thumb.setToolTip(name)
                thumb.setCursor(Qt.CursorShape.PointingHandCursor)
                layout.addWidget(thumb)

                def shown(result, target=thumb, q=query, n=a.get("name") or "image"):
                    pixmap = QPixmap()
                    pixmap.loadFromData(result[0])
                    if pixmap.isNull():
                        target.setText(n)
                        return
                    target.setPixmap(pixmap.scaled(220, 160, Qt.AspectRatioMode.KeepAspectRatio,
                                                   Qt.TransformationMode.SmoothTransformation))
                    target.mousePressEvent = lambda e, data=result[0]: save_bytes(ctx, target, n, data)
                ctx.run(lambda q=query: ctx.backend.attachment(q), shown, lambda e: thumb.setText(name), owner=thumb)
            else:
                chip = button(name, None, icon_name={"page": "link", "file": "doc"}.get(a.get("kind"), "clip"),
                              tip=ctx.dt("chat.saveAs"))
                chip.setFlat(True)
                chip.clicked.connect(lambda _=False, q=query, n=a.get("name") or "file": ctx.run(
                    lambda: ctx.backend.attachment(q), lambda r: save_bytes(ctx, self, n, r[0]), owner=self))
                layout.addWidget(chip)
        layout.addStretch(1)


class MessageView(QFrame):
    def __init__(self, doc: "ChatDoc", m: dict):
        super().__init__()
        self.doc, self.m = doc, m
        ctx = doc.ctx
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(2)
        view = doc.view or {}
        if m.get("who") == "system":
            text = m.get("text") or ""
            if not m.get("unverified") and m.get("key") and m.get("key") != "changes_since" and \
                    ctx.text.has("text", m["key"]):
                try:
                    text = ctx.text.system(m["key"], **(m.get("args") or {}))
                except (KeyError, IndexError, ValueError):
                    pass
            line = label(text + " · " + when(ctx, m.get("t") or 0), muted=m.get("key") != "failed")
            if m.get("key") == "failed":
                line.setStyleSheet("color: #c62828")
            line.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            layout.addWidget(line)
            if m.get("key") == "changes_since" and m.get("args") and not m.get("unverified"):
                details = QPlainTextEdit("\n\n".join(x for x in (m["args"].get("log"), m["args"].get("stat")) if x))
                details.setReadOnly(True)
                details.setFont(mono_font())
                details.setMaximumHeight(200)
                layout.addWidget(Fold(ctx.t("changes"), details))
            if m.get("attachments"):
                layout.addWidget(Attachments(ctx, doc.key_chat, m["attachments"]))
            return
        pinned = m.get("id") in (view.get("pins") or [])
        color = tone(ctx, m.get("who"))
        self.setObjectName("message")
        self.setStyleSheet("#message { border-%s: 3px solid %s; %s }" % (
            start_side(), color, "background: palette(alternate-base);" if m.get("kind") in ("summary", "verdict") or pinned else ""))
        name = label(who(ctx, m.get("who"), view.get("names")) +
                     (" · " + m["history"]["author"] if (m.get("history") or {}).get("author") else ""),
                     wrap=False, bold=True)
        name.setStyleSheet(f"color: {color}")
        badges = []
        for kind, key in (("summary", "summaryBadge"), ("verdict", "verdictBadge"), ("work", "workBadge"),
                          ("blind", "mode_blind")):
            if m.get("kind") == kind:
                badges.append(label(ctx.t(key), wrap=False, muted=True))
        if m.get("superseded"):
            badges.append(label(ctx.t("superseded"), wrap=False, muted=True))
        if m.get("addressed"):
            badges.append(label("→ " + who(ctx, m["addressed"]), wrap=False, muted=True))
        actions = [tool("quote", ctx.t("quote"), lambda: doc.quote(m)),
                   tool("pin", ctx.t("unpin") if pinned else ctx.t("pin"), lambda: doc.act("pin", {"id": m["id"]}),
                        checkable=True)]
        actions[1].setChecked(pinned)
        if m.get("who") in (view.get("members") or []) and not m.get("superseded"):
            actions.append(tool("redo", ctx.t("redo"), lambda: doc.act("redo", {"id": m["id"]})))
        actions.append(tool("fork", ctx.t("fork"), lambda: doc.fork(m)))
        actions.append(tool("copy", ctx.t("copy"), lambda: copy_text(ctx, m.get("text") or "")))
        layout.addWidget(row(name, *badges, "stretch", label(when(ctx, m.get("t") or 0), wrap=False, muted=True),
                             *actions, spacing=4))
        body = MarkdownView(ctx, m.get("text") or "", fit=True)
        if m.get("superseded"):
            body.setEnabled(False)
        layout.addWidget(body)
        if m.get("attachments"):
            layout.addWidget(Attachments(ctx, doc.key_chat, m["attachments"]))


class LiveView(QFrame):
    """A reply being written: elapsed time, recent activity of the CLI and the text so far."""

    def __init__(self, ctx: Context, seat: str, live: dict, names: dict | None):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        self.setObjectName("live")
        self.setStyleSheet("#live { border-%s: 3px dashed %s; }" % (start_side(), tone(ctx, seat)))
        secs = time.time() - live["t"] if live.get("t") else 0
        clock = f"{int(secs // 60)}:{int(secs % 60):02d}"
        kind = live.get("kind")
        layout.addWidget(row(label(who(ctx, seat, names), wrap=False, bold=True),
                             label(ctx.t(kind + "Badge"), wrap=False, muted=True) if kind in ("summary", "verdict") else None,
                             label("…", wrap=False), "stretch", label(clock, wrap=False, muted=True)))
        for item in (live.get("activity") or [])[-4:]:
            layout.addWidget(label("• " + str(item), muted=True))
        if live.get("text"):
            layout.addWidget(MarkdownView(ctx, live["text"], fit=True))


class Composer(QPlainTextEdit):
    """The message field: Ctrl+Enter sends, the height follows the text up to a limit."""

    def __init__(self, send, parent=None):
        super().__init__(parent)
        self.send = send
        self.setTabChangesFocus(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.textChanged.connect(self.fit)
        self.fit()

    def keyPressEvent(self, event):  # noqa: N802 (Qt name)
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and event.modifiers() & (
                Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier):
            self.send()
            return
        super().keyPressEvent(event)

    def fit(self) -> None:
        lines = max(2, min(12, int(self.document().size().height())))
        self.setFixedHeight(int(self.fontMetrics().lineSpacing() * lines + 14))


# --- the chat document ---------------------------------------------------------------------------------------------

class ChatDoc(Document):
    def __init__(self, ctx: Context, chat_key: str, drafts: Drafts):
        super().__init__(ctx, "chat:" + chat_key)
        self.key_chat = chat_key
        self.project = chat_key.split("/", 1)[0]
        self.drafts = drafts
        self.view: dict | None = None
        self.since = 0
        self.messages: dict[int, dict] = {}
        self.widgets: dict[int, MessageView] = {}
        self.pending: list = []
        self.focus_id = None
        self.stick = True
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        # Header: title, project and mode, status and the main actions.
        head = QWidget()
        head_layout = QHBoxLayout(head)
        head_layout.setContentsMargins(12, 8, 12, 8)
        self.title_label = heading("", 2)
        self.title_label.setWordWrap(False)
        self.sub_label = label("", wrap=False, muted=True)
        head_layout.addWidget(column(self.title_label, self.sub_label, spacing=0), 1)
        self.status_label = label("", wrap=False)
        head_layout.addWidget(self.status_label)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(4)
        head_layout.addLayout(self.actions)
        layout.addWidget(head)
        self.requests = ApiRequests(ctx, chat_key)
        layout.addWidget(self.requests)
        self.strip = QWidget()
        self.strip_layout = QHBoxLayout(self.strip)
        self.strip_layout.setContentsMargins(12, 0, 12, 4)
        self.strip.hide()
        self.strip_sig = None
        layout.addWidget(self.strip)
        # The log.
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        self.log = QVBoxLayout(inner)
        self.log.setContentsMargins(12, 8, 12, 8)
        self.log.setSpacing(8)
        self.log.addStretch(1)
        self.typing = QVBoxLayout()
        self.log.addLayout(self.typing)
        self.area.setWidget(inner)
        self.area.verticalScrollBar().rangeChanged.connect(self._range)
        layout.addWidget(self.area, 1)
        # Composer.
        bottom = QWidget()
        bottom_layout = QVBoxLayout(bottom)
        bottom_layout.setContentsMargins(12, 6, 12, 8)
        bottom_layout.setSpacing(4)
        self.input = Composer(self.send)
        self.input.setPlainText(drafts.get(chat_key))
        self.input.textChanged.connect(lambda: drafts.set(chat_key, self.input.toPlainText()))
        self.attach = AttachBar(ctx, lambda: self.project, self.pending)
        self.send_button = button("", self.send, icon_name="send", primary=True, tip=ctx.t("send"))
        self.send_button.setAccessibleName(ctx.t("send"))
        bottom_layout.addWidget(self.attach)
        bottom_layout.addWidget(row(self.input, self.send_button, stretch=False))
        self.hint = label(ctx.t("hintSend"), muted=True)
        bottom_layout.addWidget(self.hint)
        layout.addWidget(bottom)
        self.panel = ChatPanel(self)
        self.ticker = QTimer(self)
        self.ticker.setInterval(1000)
        self.ticker.timeout.connect(self.render_typing)
        ctx.changes.changed.connect(self._changed)
        self.refresh()

    # --- document contract ------------------------------------------------------------------------------------
    def title(self) -> str:
        return (self.view or {}).get("title") or self.key_chat.split("/", 1)[-1]

    def tooltip(self) -> str:
        return self.title()

    def icon_name(self) -> str:
        return "chat"

    def context_panel(self):
        return self.panel

    def activated(self) -> None:
        self.input.setFocus()

    def closing(self) -> None:
        self.drafts.flush()

    # --- data -------------------------------------------------------------------------------------------------
    def _changed(self, _rev: int) -> None:
        self.refresh()

    def refresh(self) -> None:
        self.ctx.call("/api/poll", {"chat": self.key_chat, "since": self.since}, self.apply,
                      self._gone, owner=self, slot="chat:" + self.key_chat, method="GET")

    def _gone(self, error) -> None:
        if self.view is None:
            self.status_label.setText(self.ctx.error_text(error))

    def apply(self, data: dict) -> None:
        c = data.get("chat")
        if not c:
            return
        if c.get("total", 0) < self.since:  # the chat was replaced (redo far back, restore): start over
            self.since = 0
            self.messages.clear()
            for widget in self.widgets.values():
                widget.deleteLater()
            self.widgets.clear()
            self.refresh()
            return
        was = self.view
        self.view = c
        bar = self.area.verticalScrollBar()
        at_end = bar.value() >= bar.maximum() - 80
        pins_changed = was is not None and was.get("pins") != c.get("pins")
        for m in c.get("messages") or []:
            if m["id"] < self.since:
                continue
            self.messages[m["id"]] = m
            self.add_message(m)
            self.since = m["id"] + 1
        if pins_changed:
            for ident in set(was.get("pins") or []) | set(c.get("pins") or []):
                self.redraw(ident)
        if was and was.get("names") != c.get("names"):
            for ident in list(self.widgets):
                self.redraw(ident)
        self.requests.update_chat(c)
        self.render_strip()
        self.render_typing()
        self.render_header(was)
        self.panel.update_chat(c)
        if was is None or was.get("title") != c.get("title"):
            self.title_changed.emit()
        if self.focus_id is not None and self.focus_id in self.widgets:
            QTimer.singleShot(50, lambda: self.focus_message(self.focus_id))
        elif c.get("messages") and (at_end or self.stick or was is None):
            self.stick = True
        if c.get("busy") and c.get("status") != "idle":
            self.ticker.start()
        else:
            self.ticker.stop()

    def _range(self, _low: int, high: int) -> None:
        if self.stick:
            self.area.verticalScrollBar().setValue(high)
            QTimer.singleShot(300, lambda: setattr(self, "stick", False))

    def add_message(self, m: dict) -> None:
        widget = MessageView(self, m)
        self.widgets[m["id"]] = widget
        self.log.insertWidget(self.log.count() - 1, widget)  # before the typing slot

    def redraw(self, ident: int) -> None:
        old = self.widgets.get(ident)
        m = self.messages.get(ident)
        if not old or not m:
            return
        widget = MessageView(self, m)
        self.log.replaceWidget(old, widget)
        old.deleteLater()
        self.widgets[ident] = widget

    def focus_message(self, ident) -> None:
        self.focus_id = ident
        widget = self.widgets.get(ident)
        if widget is None:
            return
        self.focus_id = None
        self.stick = False
        self.area.ensureWidgetVisible(widget, 0, 120)
        widget.setStyleSheet(widget.styleSheet() + " #message { background: palette(highlight); }")
        QTimer.singleShot(1200, lambda: self.redraw(ident))

    # --- rendering ------------------------------------------------------------------------------------------
    def render_header(self, was: dict | None) -> None:
        ctx, c = self.ctx, self.view
        projects = {p["id"]: p for p in getattr(ctx.window, "tree_projects", {}).values()} if ctx.window else {}
        project = projects.get(self.project) or {}
        self.title_label.setText(c.get("title") or "")
        self.title_label.setToolTip(c.get("title") or "")
        self.sub_label.setText(" · ".join(x for x in (project.get("name"), ctx.t("mode_" + c.get("mode", "discuss")),
                                                     c.get("web") and ctx.t("web"), c.get("brief") and ctx.t("brief")) if x))
        self.sub_label.setToolTip(project.get("path") or "")
        status = c.get("status", "idle")
        waiting = bool(c.get("api_requests"))
        self.status_label.setText("● " + (ctx.t("requestPending") if waiting else status_text(ctx, status, c.get("busy"))))
        self.status_label.setStyleSheet(f"color: {STATUS_COLORS['waiting' if waiting else status]}")
        signature = [status, c.get("summary_pending"), c.get("verdict_pending"), c.get("work_pending"),
                     c.get("work"), c.get("members"), (ctx.meta.get("defaults") or {}).get("work_mode")]
        if signature == getattr(self, "_actions_sig", None):
            return
        self._actions_sig = signature
        while self.actions.count():
            widget = self.actions.takeAt(0).widget()
            if widget:
                widget.deleteLater()
        if not c.get("summary_pending"):
            self.actions.addWidget(button(ctx.t("summary"), lambda: self.act("summary"), icon_name="doc"))
        if not c.get("verdict_pending"):
            self.actions.addWidget(button(ctx.t("verdict"), lambda: open_verdict(ctx, self, self.key_chat, self.view),
                                          icon_name="scale"))
        work = c.get("work") or {}
        if (ctx.meta.get("defaults") or {}).get("work_mode") and \
                any(base_of(m) in BUILTIN for m in c.get("members") or []) and not c.get("work_pending") and \
                work.get("status") not in ("running", "ready", "interrupted", "error"):
            self.actions.addWidget(button(ctx.t("implement"), lambda: open_implement(ctx, self, self.key_chat, self.view),
                                          icon_name="edit"))
        if status in ("running", "busy"):
            self.actions.addWidget(tool("pause", ctx.t("pause"), lambda: self.act("pause")))
        if status in ("paused", "idle"):
            self.actions.addWidget(tool("play", ctx.t("resume"), lambda: self.act("resume")))
        if status != "idle":
            self.actions.addWidget(tool("stop", ctx.t("stop"), lambda: self.act("stop")))
        self.input.setPlaceholderText(ctx.t("msgPhIdle") if status == "idle" else ctx.t("msgPh"))
        self.hint.setText(ctx.t("hintSend") + ("" if c.get("mode") == "ask" else "  ·  " +
                                               ctx.t("hintPause", n=c.get("max_run"))))

    def render_strip(self) -> None:
        ctx, c = self.ctx, self.view
        pattern = decision_pattern(ctx.meta)
        latest: dict[str, dict] = {}
        for ident in sorted(self.messages):
            m = self.messages[ident]
            if m.get("superseded") or m.get("who") in ("system", "owner"):
                continue
            for match in pattern.finditer(m.get("text") or ""):
                text = match.group(1).rstrip("*").strip()
                if text:
                    latest.pop(text.lower(), None)
                    latest[text.lower()] = {"id": ident, "who": m["who"], "text": text}
        decisions = list(latest.values())
        pins = [self.messages[i] for i in c.get("pins") or [] if i in self.messages]
        signature = [decisions, [m["id"] for m in pins]]
        if signature == self.strip_sig:
            return
        self.strip_sig = signature
        while self.strip_layout.count():
            widget = self.strip_layout.takeAt(0).widget()
            if widget:
                widget.deleteLater()

        def group(title, items):
            if not items:
                return None
            box = column(spacing=0)
            for x in items:
                jump = button(x["text"], None)
                jump.setFlat(True)
                jump.setStyleSheet(f"text-align: left; color: {tone(ctx, x['who'])};")
                jump.clicked.connect(lambda _=False, i=x["id"]: self.focus_message(i))
                box.layout().addWidget(jump)
            key = "strip/" + title
            fold = Fold(f"{title} · {len(items)}", box,
                        open=bool(ctx.settings and ctx.settings.value(key, False, type=bool)))
            if ctx.settings:
                fold.head.toggled.connect(lambda on: ctx.settings.setValue(key, on))
            return fold
        for widget in (group(ctx.t("decisions"), decisions),
                       group(ctx.t("pinned"), [{"id": m["id"], "who": m["who"], "text": who(ctx, m["who"]) + ": " +
                                                " ".join((m.get("text") or "").split())[:120]} for m in pins])):
            if widget:
                self.strip_layout.addWidget(widget, 1)
        self.strip.setVisible(bool(decisions or pins))

    def render_typing(self) -> None:
        c = self.view or {}
        while self.typing.count():
            widget = self.typing.takeAt(0).widget()
            if widget:
                widget.deleteLater()
        if not c.get("busy") or c.get("status") == "idle":
            return
        waiting = {item.get("who") for item in c.get("api_requests") or []}
        for seat in c["busy"]:
            if seat not in waiting:
                self.typing.addWidget(LiveView(self.ctx, seat, (c.get("live") or {}).get(seat) or {}, c.get("names")))

    # --- actions ----------------------------------------------------------------------------------------------
    def act(self, what: str, extra: dict | None = None) -> None:
        def go(ok=True):
            if ok:
                self.ctx.call("/api/chat/" + what, {"chat": self.key_chat, **(extra or {})}, lambda r: None)
        if what in ("resume", "ask", "summary", "redo") and (self.view or {}).get("api_pending"):
            allow_api(self.ctx, self, self.key_chat, self.view, go)
        else:
            go()

    def send(self) -> None:
        ctx = self.ctx
        original = self.input.toPlainText()
        text = original.strip()
        attachments = list(self.pending)
        if (not text and not attachments) or not self.input.isEnabled():
            return

        def go(ok):
            if not ok:
                return
            self.input.setEnabled(False)

            def done(_):
                for a in attachments:
                    if a in self.pending:
                        self.pending.remove(a)
                self.attach.render()
                if self.input.toPlainText() == original:
                    self.input.clear()
                self.input.setEnabled(True)
                self.input.setFocus()
                self.stick = True

            def fail(error):
                self.input.setEnabled(True)
                ctx.error(error)
            ctx.call("/api/chat/say", {"chat": self.key_chat, "text": text, "attachments": attachments}, done, fail,
                     owner=self)
        allow_api(ctx, self, self.key_chat, self.view or {}, go)

    def quote(self, m: dict) -> None:
        quoted = "\n".join("> " + line for line in (m.get("text") or "").split("\n")[:12])
        mention = f"@{m['who'].replace('~', '-')} " if m.get("who") in ((self.view or {}).get("members") or []) else ""
        self.input.setPlainText(f"{quoted}\n\n{mention}{self.input.toPlainText()}")
        self.input.setFocus()
        cursor = self.input.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.input.setTextCursor(cursor)

    def fork(self, m: dict) -> None:
        self.ctx.call("/api/chat/fork", {"chat": self.key_chat, "id": m["id"]},
                      lambda r: self.ctx.open(ChatDoc(self.ctx, r["chat"], self.drafts)))

    def rename(self) -> None:
        title = ask_text(self, self.ctx.t("rename"), self.ctx.t("renamePrompt"), self.title(), ok=self.ctx.dt("ok"))
        if title:
            self.act("rename", {"title": title})

    def delete(self) -> None:
        ctx = self.ctx
        work = (self.view or {}).get("work") or {}
        folder = (ctx.meta.get("defaults") or {}).get("chat_dir") or ".tablerond"
        warning = "\n" + ctx.t("workDropConfirm", b=work.get("branch")) if work.get("status") == "ready" else ""
        if not confirm(self, ctx.t("deleteConfirm", n=self.title(), dir=folder) + warning, ok=ctx.t("deleteChat"),
                       danger=True):
            return

        def done(_):
            self.drafts.set(self.key_chat, "")
            ctx.window.documents.close(self)
        ctx.call("/api/chat/delete", {"chat": self.key_chat, "review": work.get("review")}, done)


# --- the Details panel of a chat --------------------------------------------------------------------------------------

class ChatPanel(QTabWidget):
    """Participants and the chat's own options, side by side as two tabs of the Details dock."""

    def __init__(self, doc: ChatDoc):
        super().__init__()
        self.doc = doc
        ctx = doc.ctx
        self.participants = ParticipantsPanel(ctx, doc.key_chat)
        self.options = Scroll()
        self.addTab(self.participants, ctx.t("participants"))
        self.addTab(self.options, ctx.dt("chat.options"))
        self.signature = None

    def update_chat(self, view: dict) -> None:
        self.participants.update_chat(view)
        ctx = self.doc.ctx
        keys = ("mode", "web", "brief", "max_run", "next", "dir", "budget", "spent", "summary", "verdict", "work",
                "work_pending", "busy", "status")
        signature = [view.get(k) for k in keys]
        if signature == self.signature:
            return
        from .desktop_widgets import has_focus_inside
        if has_focus_inside(self.options):
            QTimer.singleShot(1500, lambda: self.update_chat(self.doc.view or view))
            return
        self.signature = signature
        page = self.options
        page.clear()
        chat = self.doc.key_chat
        setting = lambda patch: ctx.call("/api/chat/settings", {"chat": chat, **patch}, lambda r: None)  # noqa: E731
        work = self.work_card(view)
        if work:
            page.add(work)
        try:
            from .desktop_copies import open_copies
            page.add(row(button(ctx.dt("chat.copies"), lambda: open_copies(ctx, self, chat=chat, team=None),
                                icon_name="branch")))
        except ImportError:
            pass
        page.add(heading(ctx.t("mode"), 3))
        page.add(segmented([(m, ctx.t("mode_" + m)) for m in ("discuss", "blind", "ask")], view.get("mode"),
                           lambda v: setting({"mode": v})))
        web = checkbox(ctx.t("web"), bool(view.get("web")), lambda on: setting({"web": on}))
        web.setToolTip(ctx.t("webHelp"))
        brief = checkbox(ctx.t("brief"), bool(view.get("brief")), lambda on: setting({"brief": on}))
        brief.setToolTip(ctx.t("briefHelp"))
        page.add(web)
        page.add(brief)
        if view.get("mode") != "ask":
            pause = QSpinBox()
            pause.setRange(1, 100)
            pause.setValue(int(view.get("max_run") or 10))
            pause.setSuffix(" " + ctx.t("replies"))
            pause.editingFinished.connect(lambda: setting({"max_run": pause.value()}))
            page.add(row(label(ctx.t("autoPause"), wrap=False), pause))
        if view.get("mode") == "discuss":
            page.add(row(label(ctx.t("nextSpeaker"), wrap=False, muted=True), label(who(ctx, view.get("next")),
                                                                                    wrap=False)))
        folder = str(view.get("dir") or "")
        page.add(label(ctx.t("materials"), muted=True))
        path = QLineEdit(folder)
        path.setReadOnly(True)
        path.setCursorPosition(0)
        path.setToolTip(folder)
        page.add(row(path, tool("copy", ctx.t("copy"), lambda: copy_text(ctx, folder)), stretch=False))
        page.add(label(ctx.t("budget"), muted=True))
        page.add(Budget(ctx, view.get("budget"), lambda v: setting({"budget": v})))
        page.add(label(f"{ctx.t('spent')}: {spent_text(ctx, view.get('spent'))}", muted=True))
        formats = [("md", "exportMd"), ("html", "exportHtml"), ("json", "exportJson")]
        if view.get("summary"):
            formats.append(("summary", "exportSummary"))
        if view.get("verdict"):
            formats.append(("verdict", "exportVerdict"))
        export = button(ctx.t("export"), None, icon_name="down")
        menu = QMenu(export)
        for fmt, key in formats:
            menu.addAction(ctx.t(key), lambda f=fmt: export_chat(ctx, self, chat, f))
        export.setMenu(menu)
        page.add(row(export))
        page.add(row(button(ctx.t("tasks"), lambda: open_tasks(ctx, self, chat), icon_name="list")
                     if view.get("summary") else None,
                     button(ctx.t("rename"), self.doc.rename, icon_name="edit"),
                     button(ctx.t("deleteChat"), self.doc.delete, icon_name="trash", danger=True)))
        page.finish()

    def work_card(self, view: dict) -> QWidget | None:
        ctx, chat = self.doc.ctx, self.doc.key_chat
        w = view.get("work") or {}
        if w.get("status") not in ("running", "ready", "interrupted", "error", "unverified"):
            return None
        parts = [row(label(ctx.t("workTitle"), wrap=False, bold=True), label(who(ctx, w.get("by")), wrap=False,
                                                                            muted=True)),
                 label(ctx.t("workBranch", b=w.get("branch")), selectable=True)]
        if w.get("status") == "ready" and w.get("stat"):
            stat = QPlainTextEdit(visible_controls(w["stat"]))
            stat.setReadOnly(True)
            stat.setFont(mono_font())
            stat.setMaximumHeight(140)
            parts.append(stat)
        pending = w.get("status") in ("error", "interrupted")
        if pending:
            parts.append(label(ctx.t("workInterrupted") + " " + (w.get("error") or ""), muted=True))
        if w.get("status") == "unverified":
            parts.append(label(ctx.t("workUnverified"), muted=True))
        waiting = w.get("review") and w.get("status") == "ready" and not view.get("work_pending") and not view.get("busy")
        if waiting or (pending and not view.get("busy")):
            current = lambda: self.doc.view  # noqa: E731
            if pending:
                parts.append(row(button(ctx.t("refreshDiff"), lambda: resolve_work(ctx, self, chat, w, "refresh"),
                                        primary=True),
                                 button(ctx.t("workDrop"), lambda: resolve_work(ctx, self, chat, w, "drop"), danger=True)))
            else:
                parts.append(row(button(ctx.t("workKeep"), lambda: review_changes(ctx, self, chat, w, "keep", current),
                                        primary=True),
                                 button(ctx.t("workApply"), lambda: review_changes(ctx, self, chat, w, "apply", current)),
                                 button(ctx.t("workDrop"), lambda: resolve_work(ctx, self, chat, w, "drop"), danger=True)))
        elif w.get("status") == "running":
            parts.append(label(ctx.t("workRunningNote"), muted=True))
        return card(*parts)


# --- navigator and section --------------------------------------------------------------------------------------------

class ChatTree(QWidget):
    def __init__(self, section: "ChatsSection"):
        super().__init__()
        self.section = section
        ctx = section.ctx
        self.ctx = ctx
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(2)
        self.tree.setRootIsDecorated(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.menu)
        self.tree.itemActivated.connect(self.open_item)
        self.tree.itemClicked.connect(self.open_item)
        self.tree.itemExpanded.connect(lambda item: self.remember(item, True))
        self.tree.itemCollapsed.connect(lambda item: self.remember(item, False))
        layout.addWidget(self.tree, 1)
        self.empty = column(label(ctx.t("noProjectsLead"), muted=True),
                            button(ctx.t("addProject"), section.add_project, icon_name="folder", primary=True),
                            "stretch", margins=8)
        layout.addWidget(self.empty)
        self.add_button = button(ctx.t("addProject"), section.add_project, icon_name="folder")
        self.add_button.setFlat(True)
        layout.addWidget(self.add_button)
        self.statuses: dict | None = None
        self.refresh()
        ctx.changes.changed.connect(self._changed)
        self.clock = QTimer(self)
        self.clock.setInterval(60_000)
        self.clock.timeout.connect(self.refresh)
        self.clock.start()

    def _changed(self, _rev: int) -> None:
        self.refresh()

    def refresh(self) -> None:
        self.ctx.call("/api/tree", {}, self.render, lambda e: None, owner=self, slot="tree", method="GET")

    def remember(self, item, open_: bool) -> None:
        pid = item.data(0, Qt.ItemDataRole.UserRole + 1)
        if pid and self.ctx.settings:
            self.ctx.settings.setValue("closed/" + pid, not open_)

    def render(self, tree: dict) -> None:
        ctx = self.ctx
        projects = tree.get("projects") or []
        if ctx.window:
            ctx.window.tree_projects = {p["id"]: p for p in projects}
        self.section.projects = projects
        self.notify(projects)
        current = self.ctx.window.documents.current() if ctx.window else None
        active = current.key[5:] if current is not None and current.key.startswith("chat:") else ""
        self.tree.setUpdatesEnabled(False)
        self.tree.clear()
        for p in projects:
            top = QTreeWidgetItem([p["name"], ""])
            top.setData(0, Qt.ItemDataRole.UserRole + 1, p["id"])
            top.setToolTip(0, p["path"] if p.get("exists") else f"{ctx.t('missing')}: {p['path']}")
            font = top.font(0)
            font.setBold(True)
            top.setFont(0, font)
            if not p.get("exists"):
                top.setForeground(0, QColor("#9aa0a6"))
            self.tree.addTopLevelItem(top)
            for c in p.get("chats") or []:
                status = "waiting" if c.get("waiting") else (c.get("status") or "idle")
                text = ("⑂ " if c.get("forked") else "") + c["title"]
                spend = f"${c['usd']:.2f}  " if c.get("usd") else ""
                item = QTreeWidgetItem([text, spend + ago(ctx, c["updated"])])
                item.setData(0, Qt.ItemDataRole.UserRole, c["key"])
                item.setIcon(0, dot(STATUS_COLORS.get(status, "#9aa0a6")))
                item.setToolTip(0, c["title"] + "\n" + (ctx.t("requestPending") if c.get("waiting") else
                                                        status_text(ctx, status, c.get("busy"))))
                item.setForeground(1, QColor("#8a8f96"))
                top.addChild(item)
                if c["key"] == active:
                    self.tree.setCurrentItem(item)
            if not p.get("chats"):
                empty = QTreeWidgetItem([ctx.t("noChats"), ""])
                empty.setFlags(Qt.ItemFlag.NoItemFlags)
                top.addChild(empty)
            closed = ctx.settings and ctx.settings.value("closed/" + p["id"], False, type=bool)
            top.setExpanded(not closed)
        self.tree.resizeColumnToContents(1)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, self.tree.header().ResizeMode.Stretch)
        self.tree.setUpdatesEnabled(True)
        self.empty.setVisible(not projects)
        self.tree.setVisible(bool(projects))
        self.add_button.setVisible(bool(projects))

    def notify(self, projects: list) -> None:
        """A chat that stops working, or starts waiting for a review, is announced while the window is away."""
        now = {c["key"]: ("waiting" if c.get("waiting") else c.get("status"), c["title"], p["name"])
               for p in projects for c in p.get("chats") or []}
        before, self.statuses = self.statuses, now
        if before is None:
            return
        ctx = self.ctx
        for key, (status, title, project) in now.items():
            was = before.get(key, (None,))[0]
            if status == "waiting" and was != "waiting":
                ctx.notify(title, project + " · " + ctx.t("requestPending"))
            elif was in ("running", "busy") and status in ("paused", "idle"):
                ctx.notify(title, project + " · " + ctx.t("notifyPaused" if status == "paused" else "notifyStopped"))

    def open_item(self, item, _column=0) -> None:
        key = item.data(0, Qt.ItemDataRole.UserRole)
        if key:
            self.section.open_chat(key)

    def menu(self, point) -> None:
        item = self.tree.itemAt(point)
        if not item:
            return
        ctx = self.ctx
        menu = QMenu(self)
        key = item.data(0, Qt.ItemDataRole.UserRole)
        pid = item.data(0, Qt.ItemDataRole.UserRole + 1)
        if key:
            menu.addAction(ctx.dt("open"),
                           lambda: self.section.open_chat(key))
            menu.addAction(ctx.dt("chat.openWindow"), lambda: self.section.open_chat(key, detach=True))
        elif pid:
            project = next((p for p in self.section.projects if p["id"] == pid), {})
            menu.addAction(ctx.t("newChat") + ": " + project.get("name", ""), lambda: self.section.new_chat(pid))
            menu.addAction(ctx.t("copy") + ": " + project.get("path", ""), lambda: copy_text(ctx, project.get("path", "")))
            menu.addSeparator()
            menu.addAction(ctx.t("remove") + ": " + project.get("name", ""), lambda: self.remove(project))
        menu.exec(self.tree.viewport().mapToGlobal(point))

    def remove(self, project: dict) -> None:
        if confirm(self, self.ctx.t("removeConfirm", n=project.get("name")), danger=True):
            self.ctx.call("/api/projects/remove", {"id": project["id"]}, lambda r: self.refresh())


class ChatsSection(Section):
    key = "chats"
    icon_name = "chat"

    def __init__(self, ctx: Context):
        super().__init__(ctx)
        self.projects: list = []
        self._drafts: Drafts | None = None
        self._tree: ChatTree | None = None

    @property
    def drafts(self) -> Drafts:
        if self._drafts is None:
            self._drafts = Drafts(self.ctx)
        return self._drafts

    def title(self) -> str:
        return self.ctx.dt("chats")

    def navigator(self) -> QWidget:
        self._tree = ChatTree(self)
        return self._tree

    def menu_actions(self) -> list:
        action = QAction(self.ctx.t("addProject"), self.ctx.window)
        action.triggered.connect(self.add_project)
        return [action]

    def welcome_actions(self) -> list:
        return [(self.ctx.t("addProject"), "folder", self.add_project)]

    def add_project(self) -> None:
        def added(pid):
            if self._tree:
                self._tree.refresh()
            doc = self.ctx.find("new")
            if isinstance(doc, NewChatDoc):
                doc.form["project"] = pid
                doc.reload()
        add_project_dialog(self.ctx, self.ctx.window, added)

    def new_chat(self, project: str = "") -> None:
        doc = self.ctx.find("new")
        if isinstance(doc, NewChatDoc):
            if project:
                doc.set_project(project)
            self.ctx.open(doc)
            doc.activated()
            return
        self.ctx.open(NewChatDoc(self.ctx, self.drafts, project))

    def search(self, text: str) -> None:
        if text:
            doc = self.ctx.find("search:" + text)
            self.ctx.open(doc or SearchDoc(self.ctx, text, self.drafts))

    def open_chat(self, key: str, *, detach: bool = False) -> None:
        doc = self.ctx.find("chat:" + key) or ChatDoc(self.ctx, key, self.drafts)
        self.ctx.open(doc)
        if detach and self.ctx.window:
            self.ctx.window.documents.detach(doc)

    def restore(self, key: str):
        if key == "new":
            return NewChatDoc(self.ctx, self.drafts)
        if key.startswith("search:") and len(key) > 7:
            return SearchDoc(self.ctx, key[7:], self.drafts)
        if key.startswith("chat:"):
            chat = key[5:]
            pid, _, folder = chat.partition("/")
            try:
                tree = self.ctx.backend.call("/api/tree", {}, method="GET")
            except Exception:  # a broken registry: the document is skipped
                return None
            if any(c["key"] == chat for p in tree.get("projects") or [] if p["id"] == pid for c in p.get("chats") or []):
                return ChatDoc(self.ctx, chat, self.drafts)
        return None


SECTIONS = (ChatsSection,)
