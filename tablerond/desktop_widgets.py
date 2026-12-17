"""Desktop client building blocks shared by every section: the context object, documents, sections and the
small widgets that keep dialogs consistent (Markdown view, confirmations, progress with Stop, forms).

A section module (chats, library, teams, settings) gives the window a navigator page and opens documents in
the centre; the window shows the active document's context panel on the right. All work goes through
`Context.call`, which runs the same handler as the HTTP route of the same name on a worker thread.
"""
from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QObject, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QFont, QKeySequence, QTextDocument
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton, QSizePolicy, QTextBrowser,
                               QToolButton, QVBoxLayout, QWidget)

from .desktop_core import Backend, ChangeWatcher, Requests, Text, icon


class Context(QObject):
    """What every section needs: services, texts, the window and app-wide signals."""

    meta_changed = Signal(dict)       # /api/meta after participants, providers or settings change
    poll = Signal(dict)               # /api/poll without a chat, after each room change
    language_changed = Signal()

    def __init__(self, backend: Backend, text: Text, requests: Requests, changes: ChangeWatcher):
        super().__init__()
        self.backend, self.text, self.requests, self.changes = backend, text, requests, changes
        self.window = None            # MainWindow, set by the window itself
        self.meta: dict = {}
        self.last_poll: dict = {}
        self.settings = None          # QSettings of the desktop client (layout, preferences)

    # --- calls ------------------------------------------------------------------------------------------
    def call(self, route: str, data: dict | None = None, done: Callable | None = None, fail: Callable | None = None,
             *, owner: QObject | None = None, slot: str | None = None, method: str | None = None) -> int:
        """Run the handler of `route` on a worker; `done(result)` or `fail(error)` run on the GUI thread.
        Without `fail` the translated error goes to the status bar."""
        return self.requests.call(route, data, done, fail, owner=owner, slot=slot, method=method)

    def run(self, fn: Callable[[], Any], done: Callable | None = None, fail: Callable | None = None, *,
            owner: QObject | None = None, slot: str | None = None) -> int:
        return self.requests.run(fn, done, fail, owner=owner, slot=slot)

    # --- texts ------------------------------------------------------------------------------------------
    def t(self, key: str, **args) -> str:
        return self.text.ui(key, **args)

    def lt(self, key: str, **args) -> str:
        return self.text.lib(key, **args)

    def tt(self, key: str, **args) -> str:
        return self.text.team(key, **args)

    def dt(self, key: str, **args) -> str:
        return self.text.desk(key, **args)

    def error_text(self, error) -> str:
        return self.text.error(error)

    # --- feedback ---------------------------------------------------------------------------------------
    def toast(self, message: str, msecs: int = 5000) -> None:
        if self.window:
            self.window.statusBar().showMessage(message, msecs)

    def error(self, error) -> None:
        self.toast(self.error_text(error), 9000)

    def open(self, document: "Document", *, focus: bool = True) -> "Document":
        """Show a document in the centre, or the already open one with the same key."""
        return self.window.documents.open(document, focus=focus)

    def find(self, key: str) -> "Document | None":
        return self.window.documents.find(key)

    def notify(self, title: str, message: str) -> None:
        if self.window:
            self.window.notify(title, message)

    def refresh_meta(self) -> None:
        self.call("/api/meta", {}, self._meta, lambda e: None, slot="meta")

    def _meta(self, meta: dict) -> None:
        self.meta = meta
        self.meta_changed.emit(meta)

    # --- names ------------------------------------------------------------------------------------------
    def agent_name(self, ident: str) -> str:
        """The display name of a participant, as the page shows it."""
        base = str(ident).split("#")[0]
        info = (self.meta.get("agents") or {}).get(base) or {}
        name = info.get("name") or base
        return name + (" #" + ident.split("#", 1)[1] if "#" in str(ident) else "")


class Document(QWidget):
    """A tab in the centre: a chat, a library conversation, a team, the guide. `key` makes it unique."""

    title_changed = Signal()

    def __init__(self, ctx: Context, key: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx, self.key = ctx, key

    def title(self) -> str:
        return self.key

    def tooltip(self) -> str:
        return self.title()

    def icon_name(self) -> str:
        return "doc"

    def context_panel(self) -> QWidget | None:
        """The right-hand panel for this document (participants, details); None hides it."""
        return None

    def activated(self) -> None:
        """The document became the visible one (refresh what may have changed meanwhile)."""

    def closing(self) -> None:
        """The tab is closing. Never confirms or stops work; save a draft if needed."""


# The guide's chapters in file order; the page uses the same names (web/guide.js).
GUIDE_CHAPTERS = ("start", "window", "providers", "sharing", "talk", "files", "costs", "tasks", "work", "teams",
                  "records", "library", "components", "history", "help")


def guide_chapters(text: str) -> list[tuple[str, str]]:
    """(title, Markdown body) per "## " chapter, like the page."""
    chapters = []
    for part in text.split("\n## ")[1:]:
        title, _, body = part.strip().partition("\n")
        chapters.append((title.strip(), body.strip()))
    return chapters


class Guide(Document):
    """The offline guide: chapters on the start side, the open chapter beside them."""

    def __init__(self, ctx: Context):
        super().__init__(ctx, "guide")
        from PySide6.QtWidgets import QListWidget, QSplitter
        from . import languages
        self.chapters = guide_chapters(languages.guide(ctx.text.lang))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        split = QSplitter()
        self.index = QListWidget()
        self.index.setAccessibleName(ctx.dt("guide"))
        self.index.setWordWrap(True)
        self.index.addItems([title for title, _ in self.chapters])
        self.index.setMinimumWidth(160)
        self.view = MarkdownView(ctx)
        self.view.setContentsMargins(24, 12, 24, 12)
        split.addWidget(self.index)
        split.addWidget(self.view)
        split.setStretchFactor(1, 1)
        split.setSizes([240, 760])
        layout.addWidget(split)
        self.index.currentRowChanged.connect(self._show)
        self.show_chapter("start")

    def _show(self, row: int) -> None:
        if 0 <= row < len(self.chapters):
            title, body = self.chapters[row]
            self.view.set_markdown("## " + title + "\n\n" + body)
            self.view.verticalScrollBar().setValue(0)

    def show_chapter(self, name: str) -> None:
        row = GUIDE_CHAPTERS.index(name) if name in GUIDE_CHAPTERS else 0
        self.index.setCurrentRow(min(row, max(0, len(self.chapters) - 1)))

    def title(self) -> str:
        return self.ctx.dt("guide")

    def icon_name(self) -> str:
        return "help"


def open_guide(ctx: Context, chapter: str = "start") -> Guide:
    doc = ctx.find("guide") or Guide(ctx)
    ctx.open(doc)
    doc.show_chapter(chapter)
    return doc


def guide_button(ctx: Context, chapter: str) -> QPushButton:
    """The "Guide" button of a dialog (the page's guideButton). A modal dialog blocks the main window, so the
    chapter opens in a small window of its own that belongs to the dialog."""
    def show():
        from . import languages
        chapters = dict(guide_chapters(languages.guide(ctx.text.lang)))
        titles = list(chapters)
        index = GUIDE_CHAPTERS.index(chapter) if chapter in GUIDE_CHAPTERS else 0
        title = titles[min(index, len(titles) - 1)]
        popup = Dialog(widget.window(), title, width=560)
        popup.setModal(False)
        popup.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        view = MarkdownView(ctx, chapters[title])
        view.setMinimumHeight(380)
        popup.body.addWidget(view, 1)
        popup.buttons(None)
        popup.show()
    widget = button(ctx.dt("guide"), show, icon_name="help")
    return widget


class Section:
    """A top-level area: its navigator page and how it reopens its documents after a restart."""

    key = ""
    icon_name = "doc"

    def __init__(self, ctx: Context):
        self.ctx = ctx

    def title(self) -> str:
        return self.key

    def navigator(self) -> QWidget:
        raise NotImplementedError

    def restore(self, key: str) -> Document | None:
        """Recreate a document from its key, or None when it no longer exists."""
        return None

    def menu_actions(self) -> list[QAction]:
        """Actions for the window's menu of this section (may be empty)."""
        return []

    def settings_pages(self) -> list[tuple[str, str, Callable[[QWidget], QWidget]]]:
        """(key, title, factory) pages for the Settings dialog, most important first."""
        return []


# --- widgets ------------------------------------------------------------------------------------------------

class MarkdownView(QTextBrowser):
    """Read-only Markdown without HTML, scripts or resource loading. Links open only after a click, in the
    system browser, and only for http, https and mailto."""

    def __init__(self, ctx: Context | None = None, text: str = "", *, fit: bool = False, parent=None):
        super().__init__(parent)
        self.ctx, self.fit = ctx, fit
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.anchorClicked.connect(self._link)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        if fit:
            # Inside a message or card: no own background or scroll bar, the height follows the text.
            self.viewport().setAutoFillBackground(False)
            self.setStyleSheet("QTextBrowser { background: transparent; }")
            self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
            self.document().documentLayout().documentSizeChanged.connect(lambda _: self.updateGeometry())
        if text:
            self.set_markdown(text)

    def set_markdown(self, text: str) -> None:
        features = (QTextDocument.MarkdownFeature.MarkdownDialectGitHub.value
                    | QTextDocument.MarkdownFeature.MarkdownNoHTML.value)
        self.document().setMarkdown(text, QTextDocument.MarkdownFeature(features))

    def loadResource(self, kind, url):  # noqa: N802 (Qt name)
        return None  # no images or other resources from content

    def _link(self, url: QUrl) -> None:
        open_external(self.ctx, self, url.toString(), ask=True, schemes=("http", "https", "mailto"))

    def sizeHint(self):
        if not self.fit:
            return super().sizeHint()
        self.document().setTextWidth(max(self.viewport().width(), 200))
        return QSize(super().sizeHint().width(), int(self.document().size().height()) + 6)

    def minimumSizeHint(self):
        return self.sizeHint() if self.fit else super().minimumSizeHint()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.fit:
            self.updateGeometry()


def open_external(ctx: Context | None, parent: QWidget | None, url: str, *, ask: bool = True,
                  schemes: tuple[str, ...] = ("http", "https")) -> bool:
    """Open a web address in the system browser. Addresses come from messages, CLI output and release metadata,
    so only the given schemes are opened (never file:, custom protocol handlers or programs), after a question
    with the full address unless the user's click already named the destination."""
    target = QUrl(url or "")
    if not target.isValid() or target.scheme().lower() not in schemes or (target.scheme() != "mailto" and
                                                                          not target.host()):
        return False
    if ask and not (ctx is None or confirm(parent, ctx.dt("openLink", url=target.toString()))):
        return False
    return QDesktopServices.openUrl(target)


def plain_tip(text: str) -> str:
    """Tooltip text shown as written. Qt renders a tooltip as rich text when it looks like markup, and tooltips
    carry chat titles, paths and file names, so every dynamic tooltip goes through here."""
    import html
    return "<p style='white-space:pre-wrap'>" + html.escape(text) + "</p>" if text else ""


def label(text: str = "", *, wrap: bool = True, muted: bool = False, bold: bool = False,
          selectable: bool = False) -> QLabel:
    widget = QLabel(text)
    widget.setWordWrap(wrap)
    widget.setTextFormat(Qt.TextFormat.PlainText)  # content is never interpreted as markup
    if selectable:
        widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    if muted:
        widget.setProperty("muted", True)
    if bold:
        font = widget.font()
        font.setBold(True)
        widget.setFont(font)
    return widget


def heading(text: str, level: int = 1) -> QLabel:
    widget = label(text, bold=True)
    font = widget.font()
    font.setPointSizeF(font.pointSizeF() * {1: 1.35, 2: 1.15, 3: 1.0}.get(level, 1.0))
    widget.setFont(font)
    return widget


def button(text: str, handler: Callable | None = None, *, icon_name: str | None = None, primary: bool = False,
           danger: bool = False, tip: str | None = None) -> QPushButton:
    widget = QPushButton(text)
    if icon_name:
        widget.setIcon(icon(icon_name))
    if handler:
        widget.clicked.connect(lambda checked=False: handler())
    if primary:
        widget.setDefault(True)
        widget.setProperty("primary", True)
    if danger:
        widget.setProperty("danger", True)
    if tip:
        widget.setToolTip(plain_tip(tip))
    return widget


def tool(icon_name: str, tip: str, handler: Callable | None = None, *, checkable: bool = False) -> QToolButton:
    widget = QToolButton()
    widget.setIcon(icon(icon_name))
    widget.setToolTip(plain_tip(tip))
    widget.setAccessibleName(tip)
    widget.setAutoRaise(True)
    widget.setCheckable(checkable)
    if handler:
        widget.clicked.connect(lambda checked=False: handler())
    return widget


def row(*widgets, stretch: bool = True, spacing: int = 6) -> QWidget:
    box = QWidget()
    layout = QHBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(spacing)
    for widget in widgets:
        if widget is None:
            continue
        if widget == "stretch":
            layout.addStretch(1)
        else:
            layout.addWidget(widget)
    if stretch and "stretch" not in widgets:
        layout.addStretch(1)
    return box


def column(*widgets, margins: int = 0, spacing: int = 8) -> QWidget:
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(margins, margins, margins, margins)
    layout.setSpacing(spacing)
    for widget in widgets:
        if widget is None:
            continue
        if widget == "stretch":
            layout.addStretch(1)
        else:
            layout.addWidget(widget)
    return box


def line() -> QFrame:
    frame = QFrame()
    frame.setFrameShape(QFrame.Shape.HLine)
    frame.setFrameShadow(QFrame.Shadow.Sunken)
    return frame


def confirm(parent: QWidget | None, text: str, *, ok: str | None = None, danger: bool = False,
            title: str = "Tablerond") -> bool:
    """A yes/no question; the safe answer is the default."""
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setIcon(QMessageBox.Icon.Warning if danger else QMessageBox.Icon.Question)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(text)
    if ok:
        yes = box.addButton(ok, QMessageBox.ButtonRole.AcceptRole)
    else:
        yes = box.addButton(QMessageBox.StandardButton.Ok)
    no = box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(no if danger else yes)
    box.exec()
    return box.clickedButton() is yes


def inform(parent: QWidget | None, text: str, *, title: str = "Tablerond", error: bool = False) -> None:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setIcon(QMessageBox.Icon.Critical if error else QMessageBox.Icon.Information)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(text)
    box.exec()


def ask_text(parent: QWidget | None, title: str, prompt: str, value: str = "", *, ok: str | None = None) -> str | None:
    dialog = Dialog(parent, title)
    field = QLineEdit(value)
    field.selectAll()
    dialog.body.addWidget(label(prompt))
    dialog.body.addWidget(field)
    dialog.buttons(ok or "OK")
    return field.text().strip() if dialog.exec() == QDialog.DialogCode.Accepted else None


def pick_folder(parent: QWidget | None, title: str, start: str = "") -> str:
    return QFileDialog.getExistingDirectory(parent, title, start) or ""


def pick_file(parent: QWidget | None, title: str, start: str = "", filters: str = "") -> str:
    return QFileDialog.getOpenFileName(parent, title, start, filters)[0] or ""


def save_file(parent: QWidget | None, title: str, name: str, filters: str = "") -> str:
    return QFileDialog.getSaveFileName(parent, title, name, filters)[0] or ""


class Dialog(QDialog):
    """A dialog with a body column and a button row; Esc and the window close button cancel."""

    def __init__(self, parent: QWidget | None, title: str, *, width: int = 520):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(width)
        outer = QVBoxLayout(self)
        outer.setSpacing(10)
        self.body = QVBoxLayout()
        self.body.setSpacing(8)
        outer.addLayout(self.body, 1)
        self.box = QDialogButtonBox()
        outer.addWidget(self.box)
        self.box.rejected.connect(self.reject)
        self.box.accepted.connect(self.accept)
        self.ok_button: QPushButton | None = None

    def form(self) -> QFormLayout:
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.body.addLayout(form)
        return form

    def buttons(self, ok: str | None, cancel: str | None = None, *, danger: bool = False) -> QPushButton | None:
        # Fields stay together at the top when the dialog is made taller, unless a part (a list, a text) stretches.
        if not any(self.body.stretch(i) for i in range(self.body.count())):
            self.body.addStretch(1)
        if ok:
            self.ok_button = self.box.addButton(ok, QDialogButtonBox.ButtonRole.AcceptRole)
            self.ok_button.setDefault(not danger)
            if danger:
                self.ok_button.setProperty("danger", True)
        self.box.addButton(QDialogButtonBox.StandardButton.Close if not ok else QDialogButtonBox.StandardButton.Cancel)
        if cancel:
            self.box.buttons()[-1].setText(cancel)
        return self.ok_button


class Progress(QWidget):
    """A progress bar with a Stop button. `set(done, total)`; total 0 shows a busy bar."""

    stopped = Signal()

    def __init__(self, ctx: Context, text: str = "", parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.caption = label(text or ctx.dt("working"), wrap=False)
        self.bar = QProgressBar()
        self.bar.setTextVisible(True)
        self.stop = button(ctx.dt("stop"), self.stopped.emit, icon_name="stop")
        layout.addWidget(self.caption)
        layout.addWidget(self.bar, 1)
        layout.addWidget(self.stop)

    def set(self, done: int, total: int, caption: str | None = None) -> None:
        if caption is not None:
            self.caption.setText(caption)
        if total <= 0:
            self.bar.setRange(0, 0)
        else:
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(done * 1000 / total))


class Debounce(QObject):
    """Calls `fn` once, `msecs` after the last trigger (search fields, resize)."""

    def __init__(self, fn: Callable[[], None], msecs: int = 300, parent=None):
        super().__init__(parent)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(msecs)
        self.timer.timeout.connect(fn)

    def __call__(self, *args) -> None:
        self.timer.start()


def shortcut_action(parent: QWidget, text: str, keys: str | QKeySequence.StandardKey | None, handler: Callable,
                    icon_name: str | None = None) -> QAction:
    action = QAction(text, parent)
    if keys is not None:
        action.setShortcut(QKeySequence(keys))
    if icon_name:
        action.setIcon(icon(icon_name))
    action.triggered.connect(lambda checked=False: handler())
    parent.addAction(action)
    return action


def checkbox(text: str, checked: bool = False, handler: Callable[[bool], None] | None = None) -> QCheckBox:
    widget = QCheckBox(text)
    widget.setChecked(checked)
    if handler:
        widget.toggled.connect(handler)
    return widget


def mono_font() -> QFont:
    font = QFont("monospace")
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font


# --- formatting (same results as the page's helpers in web/app.js) -------------------------------------------

BUILTIN_TONES = {"owner": "#5b6b7f", "claude": "#c2643c", "codex": "#2f7d5b", "gemini": "#3b6fd1",
                 "antigravity": "#7b52c7", "system": "#808080"}
EXTRA_TONES = ("#a0527a", "#3c8c94", "#8a7a2a", "#5a6fb0")


def who(ctx: Context, ident, names: dict | None = None) -> str:
    """Display name of a speaker: owner, system, quoted history, a participant or its seat ('claude~2')."""
    if isinstance(ident, (list, tuple)):
        return ", ".join(who(ctx, i, names) for i in ident)
    if ident in ("owner", "system"):
        return ctx.t(ident)
    if ident == "history":
        return ctx.lt("historySpeaker")
    if names and ident in names:
        return names[ident]
    base, _, seat = str(ident or "").partition("~")
    name = ((ctx.meta.get("agents") or {}).get(base) or {}).get("name") or base
    return f"{name} {seat}" if seat else name


def tone(ctx: Context, ident) -> str:
    """A colour for a speaker: built-ins have their own, other CLIs take one of four; seats share it."""
    base = str(ident).split("~")[0]
    if base in BUILTIN_TONES:
        return BUILTIN_TONES[base]
    order = ctx.meta.get("order") or []
    builtin = [a for a in order if a in BUILTIN_TONES]
    index = max(0, order.index(base) - len(builtin)) if base in order else 0
    return EXTRA_TONES[index % len(EXTRA_TONES)]


def tokens(n) -> str:
    if n is None:
        return "—"
    if n >= 1e6:
        return f"{n / 1e6:.1f}".removesuffix(".0") + "M"
    if n >= 1e3:
        return (f"{n / 1e3:.0f}" if n >= 1e5 else f"{n / 1e3:.1f}".removesuffix(".0")) + "k"
    return str(n)


def _unit(ctx: Context, n: int, kind: str) -> str:
    from PySide6.QtCore import QLocale
    locale = QLocale(ctx.text.lang.replace("-", "_"))
    words = {"day": "d", "hour": "h", "minute": "min"}
    return f"{locale.toString(int(n))} {words[kind]}"


def duration(ctx: Context, seconds: float) -> str:
    seconds = max(0, round(seconds))
    days, hours, minutes = seconds // 86400, seconds % 86400 // 3600, seconds % 3600 // 60
    if days:
        return _unit(ctx, days, "day") + " " + _unit(ctx, hours, "hour")
    if hours:
        return _unit(ctx, hours, "hour") + " " + _unit(ctx, minutes, "minute")
    return _unit(ctx, minutes, "minute")


def when(ctx: Context, ts: float) -> str:
    """A time today, or a short date with time otherwise, in the interface language."""
    from PySide6.QtCore import QDate, QDateTime, QLocale
    moment = QDateTime.fromSecsSinceEpoch(int(ts))
    locale = QLocale(ctx.text.lang.replace("-", "_"))
    if moment.date() == QDate.currentDate():
        return locale.toString(moment.time(), QLocale.FormatType.ShortFormat)
    return locale.toString(moment, "d MMM HH:mm")


def ago(ctx: Context, ts: float) -> str:
    import time
    from PySide6.QtCore import QDateTime, QLocale
    seconds = time.time() - ts
    if seconds < 3600:
        return _unit(ctx, max(1, round(seconds / 60)), "minute")
    if seconds < 86400:
        return _unit(ctx, round(seconds / 3600), "hour")
    if seconds < 86400 * 7:
        return _unit(ctx, round(seconds / 86400), "day")
    return QLocale(ctx.text.lang.replace("-", "_")).toString(QDateTime.fromSecsSinceEpoch(int(ts)).date(), "d MMM")


def copy_text(ctx: Context, text: str) -> None:
    QApplication.clipboard().setText(text)
    ctx.toast(ctx.dt("copied"), 1500)


# --- shared composite widgets ---------------------------------------------------------------------------------

def start_side() -> str:
    """'left' or 'right': where a line begins. Style sheets are not mirrored for right-to-left languages."""
    return "right" if QApplication.layoutDirection() == Qt.LayoutDirection.RightToLeft else "left"


def closed_arrow() -> Qt.ArrowType:
    """The arrow of a closed group points along the reading direction (arrow types are not mirrored)."""
    rtl = QApplication.layoutDirection() == Qt.LayoutDirection.RightToLeft
    return Qt.ArrowType.LeftArrow if rtl else Qt.ArrowType.RightArrow


class Fold(QWidget):
    """A titled group that opens on click: rare options stay one click away instead of always on screen."""

    def __init__(self, title: str, content: QWidget | None = None, *, open: bool = False, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.head = QToolButton()
        self.head.setText(title)
        self.head.setCheckable(True)
        self.head.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.head.setAutoRaise(True)
        self.head.toggled.connect(self._toggle)
        layout.addWidget(self.head)
        self.body = content or QWidget()
        layout.addWidget(self.body)
        self.head.setChecked(open)
        self._toggle(open)

    def _toggle(self, on: bool) -> None:
        self.head.setArrowType(Qt.ArrowType.DownArrow if on else closed_arrow())
        self.body.setVisible(on)

    def set_open(self, on: bool) -> None:
        self.head.setChecked(on)


class Meter(QWidget):
    """Label, value, a thin bar that turns amber at 75 % and red at 90 %, and an optional note below."""

    def __init__(self, title: str, value: str, percent: float | None, note: str = "", parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(2)
        layout.addWidget(row(label(title, wrap=False), "stretch", label(value, wrap=False, bold=True)))
        bar = QProgressBar()
        bar.setTextVisible(False)
        bar.setFixedHeight(5)
        bar.setRange(0, 100)
        bar.setValue(int(max(0, min(100, percent or 0))))
        if percent is not None and percent >= 75:
            bar.setStyleSheet("QProgressBar::chunk { background: %s; }" % ("#c62828" if percent >= 90 else "#d08a00"))
        bar.setEnabled(percent is not None)
        layout.addWidget(bar)
        if note:
            layout.addWidget(label(note, muted=True))


def size_text(n: int) -> str:
    """Bytes as the Library shows them (KiB, MiB, GiB)."""
    n = int(n or 0)
    if n >= 1 << 30:
        return f"{n / (1 << 30):.1f} GiB"
    if n >= 1 << 20:
        return f"{round(n / (1 << 20))} MiB"
    return f"{max(1, round(n / 1024))} KiB"


class JobWatch(QObject):
    """Follows a background job of the library service (sync, index, export, component install) until it ends.
    `progress(info)` gets {"done", "total", "label"}; `done(report)` or `fail(error)` runs once at the end."""

    def __init__(self, ctx: Context, job: str, done: Callable | None = None, fail: Callable | None = None,
                 progress: Callable | None = None, owner: QObject | None = None):
        super().__init__(owner)
        self.ctx, self.job, self.done, self.fail, self.progress = ctx, job, done, fail, progress
        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self._check)
        self.timer.start()

    def stop(self) -> None:
        """Ask the job to stop; the final state still arrives through `done`/`fail`."""
        self.ctx.call("/api/library/job-cancel", {"job": self.job}, lambda r: None)

    def _check(self) -> None:
        self.ctx.call("/api/library/status", {}, self._status, lambda e: None, owner=self, slot="job:" + self.job)

    def _status(self, status: dict) -> None:
        info = (status.get("jobs") or {}).get(self.job)
        if not info:
            return
        if info.get("progress") and self.progress:
            self.progress(info["progress"])
        if info.get("state") == "running":
            return
        self.timer.stop()
        if info.get("state") == "failed":
            error = ValueError((info.get("report") or {}).get("error") or "failed")
            (self.fail or self.ctx.error)(error)
        elif self.done:
            self.done(info.get("report") or {})
        self.deleteLater()


def combo(items, current=None, handler: Callable | None = None):
    """A QComboBox of (value, text) pairs; `handler(value)` on change."""
    from PySide6.QtWidgets import QComboBox
    box = QComboBox()
    for value, text in items:
        box.addItem(str(text), value)
    if current is not None:
        index = box.findData(current)
        if index >= 0:
            box.setCurrentIndex(index)
    if handler:
        box.currentIndexChanged.connect(lambda _: handler(box.currentData()))
    return box


class Scroll(QWidget):
    """A vertical scroll area whose `layout` holds the content (side panels, settings pages)."""

    def __init__(self, parent=None, margins: int = 8):
        super().__init__(parent)
        from PySide6.QtWidgets import QScrollArea
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # content wraps instead
        self.inner = QWidget()
        self.layout_ = QVBoxLayout(self.inner)
        self.layout_.setContentsMargins(margins, margins, margins, margins)
        self.layout_.setSpacing(10)
        self.area.setWidget(self.inner)
        outer.addWidget(self.area)

    def clear(self) -> None:
        while self.layout_.count():
            item = self.layout_.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def add(self, widget) -> None:
        if widget is not None:
            self.layout_.addWidget(widget)

    def finish(self) -> None:
        self.layout_.addStretch(1)


def card(*widgets, accent: str | None = None) -> QFrame:
    """A framed block for one participant, connection or component."""
    frame = QFrame()
    frame.setFrameShape(QFrame.Shape.StyledPanel)
    frame.setProperty("card", True)
    if accent:
        frame.setStyleSheet("QFrame[card=\"true\"] { border-%s: 3px solid %s; }" % (start_side(), accent))
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(10, 8, 10, 8)
    layout.setSpacing(6)
    for widget in widgets:
        if widget is not None:
            layout.addWidget(widget)
    return frame


def has_focus_inside(widget: QWidget) -> bool:
    """True while the user edits a field inside `widget`: a refresh must not replace it then."""
    focus = QApplication.focusWidget()
    from PySide6.QtWidgets import QAbstractSpinBox, QComboBox, QLineEdit, QPlainTextEdit, QTextEdit
    return bool(focus and widget.isAncestorOf(focus) and
                isinstance(focus, (QLineEdit, QComboBox, QAbstractSpinBox, QPlainTextEdit, QTextEdit)))
