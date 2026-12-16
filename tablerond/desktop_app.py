"""The desktop window: one Qt Widgets window with a navigator on the left, documents in the centre (tabs, split,
separate windows) and the active document's details on the right. No HTTP listener and no web engine.

Started by `python run.py` when the desktop component (PySide6) is installed; `--browser` keeps the page.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import sys
import threading

from PySide6.QtCore import QByteArray, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QCloseEvent, QGuiApplication, QIcon, QKeySequence
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QDockWidget, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMenu, QPushButton, QSplitter, QStackedWidget,
                               QStyleFactory, QSystemTrayIcon, QTabBar, QTabWidget, QToolBar, QVBoxLayout, QWidget)

from . import config, languages
from .config import CFG, VERSION
from .desktop_core import Backend, ChangeWatcher, Requests, Text, icon, register, storage_file
from .desktop_widgets import (Context, Dialog, Document, MarkdownView, Section, button, column, confirm, heading,
                              label)
from .room import Room

register({
    "chats": ("Chats", "Чаты"),
    "navigator": ("Navigator", "Навигатор"),
    "details": ("Details", "Подробности"),
    "file": ("File", "Файл"),
    "view": ("View", "Вид"),
    "help": ("Help", "Справка"),
    "settings": ("Settings", "Настройки"),
    "quit": ("Quit", "Выйти"),
    "show": ("Show Tablerond", "Показать Tablerond"),
    "splitView": ("Split view", "Разделить окно"),
    "moveOther": ("Move to the other side", "Переместить на другую сторону"),
    "newWindow": ("Open in a new window", "Открыть в новом окне"),
    "closeTab": ("Close tab", "Закрыть вкладку"),
    "closeOthers": ("Close other tabs", "Закрыть остальные вкладки"),
    "resetLayout": ("Reset layout", "Сбросить расположение"),
    "zoomIn": ("Zoom in", "Крупнее"),
    "zoomOut": ("Zoom out", "Мельче"),
    "zoomReset": ("Actual size", "Обычный размер"),
    "theme": ("Theme", "Тема"),
    "themeSystem": ("As in the system", "Как в системе"),
    "themeLight": ("Light", "Светлая"),
    "themeDark": ("Dark", "Тёмная"),
    "language": ("Language", "Язык"),
    "languageAuto": ("As in the system", "Как в системе"),
    "languageRestart": ("The language changes after a restart of Tablerond.", "Язык сменится после перезапуска Tablerond."),
    "guide": ("Guide", "Руководство"),
    "about": ("About Tablerond", "О Tablerond"),
    "aboutText": ("Tablerond {version}\nAI participants discuss your project; you moderate.\nData folder: {data}",
                  "Tablerond {version}\nИИ-участники обсуждают ваш проект, вы ведёте обсуждение.\nПапка данных: {data}"),
    "openBrowser": ("Open the browser version", "Открыть версию для браузера"),
    "openBrowserHint": ("Starts the page version of Tablerond next to this window, for actions not yet in the window.",
                        "Запускает версию Tablerond для браузера рядом с этим окном."),
    "searchAll": ("Search all conversations…  (Ctrl+K)", "Поиск по всем беседам…  (Ctrl+K)"),
    "welcome": ("Welcome to Tablerond", "Добро пожаловать в Tablerond"),
    "welcomeLead": ("Start a discussion about a project, or open the Library to find an earlier conversation.",
                    "Начните обсуждение проекта или откройте Библиотеку, чтобы найти прежнюю беседу."),
    "start": ("Start", "Начало"),
    "workRunning": ("{n} task(s) are still running.", "Ещё выполняется задач: {n}."),
    "keepRunning": ("Keep running in the background", "Продолжить в фоне"),
    "stopQuit": ("Stop and quit", "Остановить и выйти"),
    "backgroundNote": ("Tablerond keeps working. Open it again from the tray icon.",
                       "Tablerond продолжает работу. Откройте его снова из значка в трее."),
    "notifications": ("Notifications", "Уведомления"),
    "notifyOff": ("Off", "Выключены"),
    "notifyPlain": ("Without message text", "Без текста сообщений"),
    "notifyFull": ("With message text", "С текстом сообщений"),
    "noDesktop": ("The desktop window needs the Desktop window (Qt) component. Install it in Library → Optional components, or start with --browser.",
                  "Для окна программы нужен компонент «Настольное окно (Qt)». Установите его в разделе Библиотека → Дополнительные компоненты или запустите с --browser."),
    "jobs": ("{n} running", "Выполняется: {n}"),
    "general": ("General", "Общие"),
    "settingsLead": ("The most used settings come first. Changes apply at once.",
                     "Сначала самые нужные настройки. Изменения применяются сразу."),
})

SECTIONS = ("desktop_chats", "desktop_library", "desktop_teams", "desktop_settings")


# --- documents in the centre --------------------------------------------------------------------------------

class Tabs(QTabWidget):
    def __init__(self, area: "Documents"):
        super().__init__()
        self.area = area
        self.setDocumentMode(True)
        self.setTabsClosable(True)
        self.setMovable(True)
        self.setElideMode(Qt.TextElideMode.ElideRight)
        self.tabBar().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabBar().customContextMenuRequested.connect(self._menu)
        self.tabCloseRequested.connect(lambda i: self.area.close(self.widget(i)))
        self.currentChanged.connect(lambda _: self.area.changed())

    def _menu(self, pos) -> None:
        index = self.tabBar().tabAt(pos)
        if index < 0:
            return
        doc = self.widget(index)
        ctx = self.area.ctx
        menu = QMenu(self)
        menu.addAction(ctx.dt("closeTab"), lambda: self.area.close(doc))
        menu.addAction(ctx.dt("closeOthers"), lambda: [self.area.close(self.widget(i)) for i in
                                                        reversed(range(self.count())) if self.widget(i) is not doc])
        menu.addSeparator()
        menu.addAction(icon("split"), ctx.dt("moveOther"), lambda: self.area.move_other(doc))
        menu.addAction(icon("window"), ctx.dt("newWindow"), lambda: self.area.detach(doc))
        menu.exec(self.tabBar().mapToGlobal(pos))


class Detached(QMainWindow):
    """A document in its own window. Closing the window returns nothing to confirm: the work goes on."""

    def __init__(self, area: "Documents", doc: Document):
        super().__init__()
        self.area, self.doc = area, doc
        self.setWindowTitle(f"{doc.title()} — Tablerond")
        self.setCentralWidget(doc)
        doc.title_changed.connect(lambda: self.setWindowTitle(f"{doc.title()} — Tablerond"))
        self.resize(900, 700)

    def closeEvent(self, event: QCloseEvent) -> None:
        self.area.windows.discard(self)
        self.doc.closing()
        self.doc.deleteLater()
        event.accept()


class Documents(QWidget):
    """Up to two tab groups side by side; a document lives in exactly one group or window."""

    current_changed = Signal(object)

    def __init__(self, ctx: Context, welcome):
        super().__init__()
        self.ctx, self.welcome = ctx, welcome
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.groups = [Tabs(self), Tabs(self)]
        for group in self.groups:
            self.splitter.addWidget(group)
        self.groups[1].hide()
        layout.addWidget(self.splitter)
        self.windows: set[Detached] = set()
        self.focused = self.groups[0]
        for group in self.groups:
            group.currentChanged.connect(lambda _, g=group: self._focus(g))
            group.tabBarClicked.connect(lambda _, g=group: self._focus(g))

    def _focus(self, group: Tabs) -> None:
        if group.count():
            self.focused = group
        self.changed()

    def all(self) -> list[Document]:
        docs = [g.widget(i) for g in self.groups for i in range(g.count())]
        return docs + [w.doc for w in self.windows]

    def find(self, key: str) -> Document | None:
        return next((d for d in self.all() if d.key == key), None)

    def open(self, doc: Document, *, focus: bool = True, group: int | None = None) -> Document:
        existing = self.find(doc.key)
        if existing is not None:
            if existing is not doc:
                doc.deleteLater()
            self.show_doc(existing)
            return existing
        target = self.groups[group] if group is not None else (self.focused if self.focused.isVisible() else
                                                                self.groups[0])
        if target is self.groups[1]:
            target.show()
        index = target.addTab(doc, icon(doc.icon_name()), doc.title())
        target.setTabToolTip(index, doc.tooltip())
        doc.title_changed.connect(lambda d=doc: self._retitle(d))
        if focus:
            target.setCurrentIndex(index)
            self.focused = target
        self.changed()
        return doc

    def _retitle(self, doc: Document) -> None:
        for group in self.groups:
            index = group.indexOf(doc)
            if index >= 0:
                group.setTabText(index, doc.title())
                group.setTabToolTip(index, doc.tooltip())

    def show_doc(self, doc: Document) -> None:
        for group in self.groups:
            index = group.indexOf(doc)
            if index >= 0:
                group.setCurrentIndex(index)
                self.focused = group
                doc.setFocus()
                return
        for window in self.windows:
            if window.doc is doc:
                window.show()
                window.raise_()
                window.activateWindow()

    def close(self, doc: Document | None) -> None:
        if doc is None:
            return
        for group in self.groups:
            index = group.indexOf(doc)
            if index >= 0:
                group.removeTab(index)
                doc.closing()
                doc.deleteLater()
        if not self.groups[1].count():
            self.groups[1].hide()
            self.focused = self.groups[0]
        self.changed()

    def move_other(self, doc: Document) -> None:
        source = next(g for g in self.groups if g.indexOf(doc) >= 0)
        target = self.groups[1] if source is self.groups[0] else self.groups[0]
        source.removeTab(source.indexOf(doc))
        target.show()
        target.setCurrentIndex(target.addTab(doc, icon(doc.icon_name()), doc.title()))
        self.focused = target
        if not self.groups[1].count():
            self.groups[1].hide()
        self.changed()

    def split(self) -> None:
        doc = self.current()
        if doc is not None and self.focused is self.groups[0] and self.groups[0].count() > 1:
            self.move_other(doc)
        elif self.groups[1].count():
            for doc in [self.groups[1].widget(i) for i in range(self.groups[1].count())]:
                self.groups[1].removeTab(self.groups[1].indexOf(doc))
                self.groups[0].addTab(doc, icon(doc.icon_name()), doc.title())
            self.groups[1].hide()
            self.changed()

    def detach(self, doc: Document) -> None:
        for group in self.groups:
            index = group.indexOf(doc)
            if index >= 0:
                group.removeTab(index)
        window = Detached(self, doc)
        self.windows.add(window)
        window.show()
        doc.show()
        if not self.groups[1].count():
            self.groups[1].hide()
        self.changed()

    def current(self) -> Document | None:
        doc = self.focused.currentWidget() if self.focused.count() else self.groups[0].currentWidget()
        return doc

    def changed(self) -> None:
        empty = not any(g.count() for g in self.groups)
        if empty and self.welcome:
            self.welcome()
            return
        doc = self.current()
        if doc is not None:
            doc.activated()
        self.current_changed.emit(doc)

    def keys(self) -> list[list[str]]:
        return [[g.widget(i).key for i in range(g.count())] for g in self.groups]


class Welcome(Document):
    def __init__(self, ctx: Context, actions: list[tuple[str, str, object]]):
        super().__init__(ctx, "welcome")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(48, 48, 48, 48)
        layout.addWidget(heading(ctx.dt("welcome")))
        layout.addWidget(label(ctx.dt("welcomeLead"), muted=True))
        for text, icon_name, handler in actions:
            layout.addWidget(button(text, handler, icon_name=icon_name), 0, Qt.AlignmentFlag.AlignLeft)
        layout.addStretch(1)

    def title(self) -> str:
        return self.ctx.dt("start")

    def icon_name(self) -> str:
        return "check"


class Guide(Document):
    def __init__(self, ctx: Context):
        super().__init__(ctx, "guide")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        view = MarkdownView(ctx)
        view.setContentsMargins(24, 12, 24, 12)
        view.set_markdown(languages.guide(ctx.text.lang))
        layout.addWidget(view)

    def title(self) -> str:
        return self.ctx.dt("guide")

    def icon_name(self) -> str:
        return "help"


# --- settings -----------------------------------------------------------------------------------------------

class Settings(Dialog):
    """Pages from every section in priority order; each page saves its own changes at once."""

    def __init__(self, window: "MainWindow", page: str | None = None):
        super().__init__(window, window.ctx.dt("settings"), width=860)
        self.resize(940, 640)
        ctx = window.ctx
        self.body.addWidget(label(ctx.dt("settingsLead"), muted=True))
        split = QSplitter()
        self.pages = QListWidget()
        self.pages.setMaximumWidth(240)
        self.stack = QStackedWidget()
        split.addWidget(self.pages)
        split.addWidget(self.stack)
        split.setStretchFactor(1, 1)
        self.body.addWidget(split, 1)
        self.factories = []
        for key, title, factory in window.settings_pages():
            item = QListWidgetItem(title)
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.pages.addItem(item)
            self.factories.append(factory)
            self.stack.addWidget(QWidget())
        self.built: set[int] = set()
        self.pages.currentRowChanged.connect(self._show)
        self.buttons(None)
        keys = [self.pages.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.pages.count())]
        self.pages.setCurrentRow(keys.index(page) if page in keys else 0)

    def _show(self, index: int) -> None:
        if index < 0:
            return
        if index not in self.built:
            self.built.add(index)
            page = self.factories[index](self)
            old = self.stack.widget(index)
            self.stack.insertWidget(index, page)
            self.stack.removeWidget(old)
            old.deleteLater()
        self.stack.setCurrentIndex(index)


def general_page(window: "MainWindow"):
    """Language, theme, zoom and notifications: the window's own preferences."""
    from PySide6.QtWidgets import QComboBox, QFormLayout

    def build(parent):
        ctx = window.ctx
        page = QWidget(parent)
        form = QFormLayout(page)
        lang = QComboBox()
        lang.addItem(ctx.dt("languageAuto"), "auto")
        for code, (name, _) in languages.LANGUAGES.items():
            lang.addItem(name, code)
        lang.setCurrentIndex(max(0, lang.findData(window.prefs.value("language", "auto"))))
        note = label("", muted=True)

        def set_lang(_):
            window.prefs.setValue("language", lang.currentData())
            note.setText(ctx.dt("languageRestart"))
        lang.currentIndexChanged.connect(set_lang)
        form.addRow(ctx.dt("language"), column(lang, note))
        theme = QComboBox()
        for key in ("system", "light", "dark"):
            theme.addItem(ctx.dt("theme" + key.title()), key)
        theme.setCurrentIndex(max(0, theme.findData(window.prefs.value("theme", "system"))))
        theme.currentIndexChanged.connect(lambda _: window.set_theme(theme.currentData()))
        form.addRow(ctx.dt("theme"), theme)
        notes = QComboBox()
        for key in ("off", "plain", "full"):
            notes.addItem(ctx.dt("notify" + key.title()), key)
        notes.setCurrentIndex(max(0, notes.findData(window.prefs.value("notifications", "off"))))
        notes.currentIndexChanged.connect(lambda _: window.prefs.setValue("notifications", notes.currentData()))
        form.addRow(ctx.dt("notifications"), notes)
        form.addRow("", button(ctx.dt("resetLayout"), window.reset_layout))
        return page
    return ("general", window.ctx.dt("general"), build)


# --- main window --------------------------------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self, ctx: Context, prefs: QSettings):
        super().__init__()
        self.ctx, self.prefs = ctx, prefs
        ctx.window = self
        ctx.settings = prefs
        self.setObjectName("main")
        self.setWindowTitle("Tablerond" + (" · demo" if CFG.get("demo") else ""))
        self.setWindowIcon(app_icon())
        self.resize(1280, 820)
        self.quitting = False
        self.sections: list[Section] = []
        for name in SECTIONS:
            try:
                module = importlib.import_module("." + name, __package__)
            except ModuleNotFoundError as error:
                if error.name != f"{__package__}.{name}":
                    raise
                continue
            self.sections.extend(cls(ctx) for cls in getattr(module, "SECTIONS", ()))
        self.welcome_doc = None
        self.documents = Documents(ctx, self._welcome)
        self.setCentralWidget(self.documents)
        self.documents.current_changed.connect(self._current)
        self._build_navigator()
        self._build_details()
        self._build_toolbar()
        self._build_menus()
        self.jobs = QLabel()
        self.statusBar().addPermanentWidget(self.jobs)
        ctx.requests.failed.connect(lambda message: self.statusBar().showMessage(message, 9000))
        ctx.changes.changed.connect(lambda rev: ctx.call("/api/poll", {}, self._polled, lambda e: None, slot="poll"))
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(app_icon(), self)
            menu = QMenu()
            menu.addAction(ctx.dt("show"), self.bring_up)
            menu.addSeparator()
            menu.addAction(ctx.dt("quit"), self.quit)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(lambda reason: self.bring_up()
                                        if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
            self.tray.setToolTip("Tablerond")
            self.tray.show()
        self._restore()

    # --- layout ------------------------------------------------------------------------------------------
    def _build_navigator(self) -> None:
        ctx = self.ctx
        self.nav_dock = QDockWidget(ctx.dt("navigator"), self)
        self.nav_dock.setObjectName("navigator")
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(4, 4, 4, 4)
        self.nav_tabs = QTabBar()
        self.nav_tabs.setExpanding(True)
        self.nav_stack = QStackedWidget()
        for section in self.sections:
            try:
                page = section.navigator()
            except NotImplementedError:
                continue
            self.nav_tabs.addTab(icon(section.icon_name), section.title())
            self.nav_tabs.setTabData(self.nav_tabs.count() - 1, section.key)
            self.nav_stack.addWidget(page)
        self.nav_tabs.currentChanged.connect(self.nav_stack.setCurrentIndex)
        layout.addWidget(self.nav_tabs)
        layout.addWidget(self.nav_stack, 1)
        gear = button(ctx.dt("settings"), self.open_settings, icon_name="gear")
        gear.setFlat(True)
        layout.addWidget(gear)
        self.nav_dock.setWidget(box)
        self.nav_dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable |
                                  QDockWidget.DockWidgetFeature.DockWidgetFloatable |
                                  QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.nav_dock)

    def show_section(self, key: str) -> None:
        for i in range(self.nav_tabs.count()):
            if self.nav_tabs.tabData(i) == key:
                self.nav_tabs.setCurrentIndex(i)
                self.nav_dock.show()

    def _build_details(self) -> None:
        self.details_dock = QDockWidget(self.ctx.dt("details"), self)
        self.details_dock.setObjectName("details")
        self.details = QStackedWidget()
        self.details_empty = QWidget()
        self.details.addWidget(self.details_empty)
        self.details_dock.setWidget(self.details)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.details_dock)
        self._panels: dict[int, QWidget] = {}

    def _current(self, doc: Document | None) -> None:
        panel = doc.context_panel() if doc is not None else None
        if panel is None:
            self.details.setCurrentWidget(self.details_empty)
            self.details_dock.setVisible(False if self.prefs.value("detailsAuto", True, type=bool) else
                                         self.details_dock.isVisible())
            return
        if self.details.indexOf(panel) < 0:
            self.details.addWidget(panel)
        self.details.setCurrentWidget(panel)
        if self.prefs.value("detailsAuto", True, type=bool):
            self.details_dock.show()
        # Panels of closed documents leave the stack with their documents.
        for i in reversed(range(self.details.count())):
            widget = self.details.widget(i)
            if widget not in (self.details_empty, panel) and not any(d.context_panel() is widget for d in
                                                                         self.documents.all()):
                self.details.removeWidget(widget)

    def _build_toolbar(self) -> None:
        ctx = self.ctx
        bar = QToolBar(ctx.dt("navigator"), self)
        bar.setObjectName("toolbar")
        bar.setMovable(False)
        bar.setIconSize(QSize(18, 18))
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.new_chat_action = QAction(icon("plus"), ctx.t("newChat") if ctx.text.has("ui", "newChat") else "New chat",
                                       self)
        self.new_chat_action.setShortcut(QKeySequence.StandardKey.New)
        self.new_chat_action.triggered.connect(lambda: self.section_call("new_chat"))
        bar.addAction(self.new_chat_action)
        spacer = QWidget()
        spacer.setFixedWidth(12)
        bar.addWidget(spacer)
        self.search = QLineEdit()
        self.search.setPlaceholderText(ctx.dt("searchAll"))
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setMaximumWidth(520)
        self.search.returnPressed.connect(lambda: self.section_call("search", self.search.text().strip()))
        bar.addWidget(self.search)
        focus = QAction(self)
        focus.setShortcut(QKeySequence("Ctrl+K"))
        focus.triggered.connect(lambda: (self.search.setFocus(), self.search.selectAll()))
        self.addAction(focus)
        stretch = QWidget()
        stretch.setSizePolicy(stretch.sizePolicy().horizontalPolicy().Expanding,
                              stretch.sizePolicy().verticalPolicy().Preferred)
        bar.addWidget(stretch)
        bar.addAction(icon("gear"), ctx.dt("settings"), self.open_settings)
        bar.addAction(icon("help"), ctx.dt("guide"), self.open_guide)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, bar)

    def _build_menus(self) -> None:
        ctx = self.ctx
        menu = self.menuBar().addMenu(ctx.dt("file"))
        menu.addAction(self.new_chat_action)
        for section in self.sections:
            actions = section.menu_actions()
            if actions:
                menu.addSeparator()
                for action in actions:
                    menu.addAction(action)
        menu.addSeparator()
        settings = menu.addAction(icon("gear"), ctx.dt("settings"), self.open_settings)
        settings.setShortcut(QKeySequence.StandardKey.Preferences)
        settings.setMenuRole(QAction.MenuRole.PreferencesRole)
        menu.addAction(ctx.dt("openBrowser"), self.open_browser).setToolTip(ctx.dt("openBrowserHint"))
        menu.addSeparator()
        quit_action = menu.addAction(ctx.dt("quit"), self.quit)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.setMenuRole(QAction.MenuRole.QuitRole)
        view = self.menuBar().addMenu(ctx.dt("view"))
        view.addAction(self.nav_dock.toggleViewAction())
        view.addAction(self.details_dock.toggleViewAction())
        split = view.addAction(icon("split"), ctx.dt("splitView"), self.documents.split)
        split.setShortcut(QKeySequence("Ctrl+\\"))
        view.addSeparator()
        view.addAction(ctx.dt("zoomIn"), lambda: self.zoom(1)).setShortcut(QKeySequence.StandardKey.ZoomIn)
        view.addAction(ctx.dt("zoomOut"), lambda: self.zoom(-1)).setShortcut(QKeySequence.StandardKey.ZoomOut)
        view.addAction(ctx.dt("zoomReset"), lambda: self.zoom(0)).setShortcut(QKeySequence("Ctrl+0"))
        themes = view.addMenu(ctx.dt("theme"))
        group = QActionGroup(self)
        for key in ("system", "light", "dark"):
            action = themes.addAction(ctx.dt("theme" + key.title()), lambda k=key: self.set_theme(k))
            action.setCheckable(True)
            action.setChecked(self.prefs.value("theme", "system") == key)
            group.addAction(action)
        view.addSeparator()
        view.addAction(ctx.dt("resetLayout"), self.reset_layout)
        close_tab = QAction(self)
        close_tab.setShortcut(QKeySequence.StandardKey.Close)
        close_tab.triggered.connect(lambda: self.documents.close(self.documents.current()))
        self.addAction(close_tab)
        help_menu = self.menuBar().addMenu(ctx.dt("help"))
        help_menu.addAction(icon("help"), ctx.dt("guide"), self.open_guide).setShortcut(QKeySequence.StandardKey.HelpContents)
        about = help_menu.addAction(ctx.dt("about"), self.about)
        about.setMenuRole(QAction.MenuRole.AboutRole)

    # --- actions -----------------------------------------------------------------------------------------
    def section_call(self, name: str, *args) -> None:
        """Run the first section that offers `name` (new_chat, search, add_project)."""
        for section in self.sections:
            fn = getattr(section, name, None)
            if callable(fn):
                fn(*args)
                return

    def settings_pages(self) -> list:
        pages = []
        for section in self.sections:
            pages.extend(section.settings_pages())
        pages.insert(min(1, len(pages)), general_page(self))
        return pages

    def open_settings(self, page: str | None = None) -> None:
        Settings(self, page).exec()

    def open_guide(self) -> None:
        self.ctx.open(Guide(self.ctx))

    def about(self) -> None:
        from .desktop_widgets import inform
        inform(self, self.ctx.dt("aboutText", version=VERSION, data=str(config.SETTINGS_PATH.parent)))

    def open_browser(self) -> None:
        """The compatibility client: the page served by a second process on loopback, with its own key."""
        import subprocess
        command = [sys.executable, "-I", "-X", "utf8", "-m", "tablerond", "--browser", "--open",
                   "--data", str(config.SETTINGS_PATH.parent)] + (["--demo"] if CFG.get("demo") else [])
        if getattr(sys, "frozen", False):
            command = [sys.executable, "--browser", "--open", "--data", str(config.SETTINGS_PATH.parent)]
        subprocess.Popen(command, cwd=str(config.HOME), start_new_session=True)

    def _welcome(self) -> None:
        actions = [(self.new_chat_action.text(), "plus", self.new_chat_action.trigger)]
        for section in self.sections:
            actions.extend(getattr(section, "welcome_actions", lambda: [])())
        actions.append((self.ctx.dt("guide"), "help", self.open_guide))
        QTimer.singleShot(0, lambda: self.documents.open(Welcome(self.ctx, actions)))

    def zoom(self, step: int) -> None:
        size = int(self.prefs.value("zoom", 0, type=int))
        size = 0 if step == 0 else max(-4, min(8, size + step))
        self.prefs.setValue("zoom", size)
        apply_zoom(size)

    def set_theme(self, key: str) -> None:
        self.prefs.setValue("theme", key)
        apply_theme(key)

    def notify(self, title: str, message: str) -> None:
        mode = self.prefs.value("notifications", "off")
        if mode == "off" or self.isActiveWindow() or not self.tray:
            return
        self.tray.showMessage(title, message if mode == "full" else "", app_icon(), 6000)

    def bring_up(self) -> None:
        self.show()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.raise_()
        self.activateWindow()

    def _polled(self, data: dict) -> None:
        self.ctx.last_poll = data
        self.ctx.poll.emit(data)
        if data.get("agents_rev") != getattr(self, "_agents_rev", None):
            self._agents_rev = data.get("agents_rev")
            self.ctx.refresh_meta()
        running = active_work(self.ctx)
        self.jobs.setText(self.ctx.dt("jobs", n=running) if running else "")

    # --- persistence -------------------------------------------------------------------------------------
    def _restore(self) -> None:
        geometry = self.prefs.value("geometry")
        if isinstance(geometry, QByteArray) and not geometry.isEmpty():
            self.restoreGeometry(geometry)  # Qt moves a window that lies outside every screen back on one
        state = self.prefs.value("state")
        if isinstance(state, QByteArray) and not state.isEmpty():
            self.restoreState(state)
        try:
            groups = json.loads(self.prefs.value("documents", "[]"))
        except (TypeError, ValueError):
            groups = []
        for index, keys in enumerate(groups[:2] if isinstance(groups, list) else []):
            for key in keys if isinstance(keys, list) else []:
                doc = self.restore_doc(str(key))
                if doc is not None:
                    self.documents.open(doc, focus=False, group=index)
        if not self.documents.all():
            self._welcome()
        else:
            self.documents.changed()
        self.nav_tabs.setCurrentIndex(int(self.prefs.value("section", 0, type=int)))

    def restore_doc(self, key: str) -> Document | None:
        if key == "guide":
            return Guide(self.ctx)
        for section in self.sections:
            try:
                doc = section.restore(key)
            except Exception:  # a document that cannot be reopened is skipped, never fatal
                doc = None
            if doc is not None:
                return doc
        return None

    def save_layout(self) -> None:
        self.prefs.setValue("geometry", self.saveGeometry())
        self.prefs.setValue("state", self.saveState())
        keys = [[k for k in group if k != "welcome"] for group in self.documents.keys()]
        self.prefs.setValue("documents", json.dumps(keys))
        self.prefs.setValue("section", self.nav_tabs.currentIndex())
        self.prefs.sync()

    def reset_layout(self) -> None:
        for key in ("geometry", "state"):
            self.prefs.remove(key)
        self.removeDockWidget(self.nav_dock)
        self.removeDockWidget(self.details_dock)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.nav_dock)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.details_dock)
        for dock in (self.nav_dock, self.details_dock):
            dock.setFloating(False)
            dock.show()
        self.resizeDocks([self.nav_dock, self.details_dock], [300, 320], Qt.Orientation.Horizontal)
        screen = self.screen().availableGeometry()
        self.resize(min(1280, screen.width() - 40), min(820, screen.height() - 40))
        self.move(screen.center() - self.rect().center())
        self.documents.split() if self.documents.groups[1].count() else None
        self.prefs.setValue("zoom", 0)
        apply_zoom(0)

    # --- lifecycle ---------------------------------------------------------------------------------------
    def closeEvent(self, event: QCloseEvent) -> None:
        """Closing the window is not quitting while work runs: the owner chooses, and nothing is confirmed."""
        if self.quitting:
            event.accept()
            return
        running = active_work(self.ctx)
        if not running:
            self.save_layout()
            event.accept()
            self.quitting = True
            QApplication.quit()
            return
        choice = self._ask_running(running)
        if choice == "background" and self.tray:
            self.save_layout()
            self.hide()
            self.tray.showMessage("Tablerond", self.ctx.dt("backgroundNote"), app_icon(), 5000)
            event.ignore()
        elif choice == "quit":
            self.save_layout()
            self.quitting = True
            event.accept()
            QApplication.quit()
        else:
            event.ignore()

    def _ask_running(self, running: int) -> str:
        from PySide6.QtWidgets import QMessageBox
        box = QMessageBox(self)
        box.setWindowTitle("Tablerond")
        box.setIcon(QMessageBox.Icon.Question)
        box.setText(self.ctx.dt("workRunning", n=running))
        keep = box.addButton(self.ctx.dt("keepRunning"), QMessageBox.ButtonRole.AcceptRole) if self.tray else None
        stop = box.addButton(self.ctx.dt("stopQuit"), QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(keep or cancel)
        box.exec()
        clicked = box.clickedButton()
        return "background" if clicked is keep and keep else "quit" if clicked is stop else "cancel"

    def quit(self) -> None:
        if active_work(self.ctx) and self._ask_running(active_work(self.ctx)) != "quit":
            return
        self.save_layout()
        self.quitting = True
        QApplication.quit()


def active_work(ctx: Context) -> int:
    """Running replies, library jobs and working-copy turns: what quitting would stop."""
    count = 0
    for chat in list(ctx.backend.room.chats.values()):
        try:
            count += chat.status() == "running"
        except Exception:
            pass
    try:
        jobs = ctx.backend.library.jobs
        count += sum(1 for job in list(jobs.values()) if job.get("state") == "running")
    except Exception:
        pass
    return count


# --- application --------------------------------------------------------------------------------------------

_BASE_POINT_SIZE = 0.0


def apply_zoom(step: int) -> None:
    global _BASE_POINT_SIZE
    app = QApplication.instance()
    font = app.font()
    if not _BASE_POINT_SIZE:
        _BASE_POINT_SIZE = font.pointSizeF()
    font.setPointSizeF(max(6.0, _BASE_POINT_SIZE * (1 + 0.1 * step)))
    app.setFont(font)


def apply_theme(key: str) -> None:
    hints = QGuiApplication.styleHints()
    scheme = {"light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark}.get(key, Qt.ColorScheme.Unknown)
    if hasattr(hints, "setColorScheme"):
        hints.setColorScheme(scheme)


STYLE = """
QLabel[muted="true"] { color: palette(placeholder-text); }
QPushButton[primary="true"] { font-weight: 600; }
QPushButton[danger="true"] { color: #c62828; }
QTabBar::tab { padding: 5px 12px; }
QDockWidget::title { padding: 4px 6px; }
"""


def app_icon() -> QIcon:
    path = config.HOME / "desktop" / "Tablerond.png"
    return QIcon(str(path)) if path.exists() else icon("chat")


def instance_name() -> str:
    """One window per data folder: a second start hands over to the first and exits."""
    seed = str(config.SETTINGS_PATH.parent.resolve()) + ("|demo" if CFG.get("demo") else "")
    return "tablerond-" + hashlib.sha256(seed.encode()).hexdigest()[:24]


def handover(name: str) -> bool:
    socket = QLocalSocket()
    socket.connectToServer(name)
    if not socket.waitForConnected(400):
        return False
    socket.write(b"show\n")
    socket.flush()
    socket.waitForBytesWritten(400)
    socket.disconnectFromServer()
    return True


def create(room: Room, *, single: bool = True, detect: bool = True):
    """Build the application and its window; returns (app, window, close) or None when another window of the
    same data folder took over. `close()` stops the services after the event loop ends."""
    from .clis import detect_all
    QApplication.setApplicationName("Tablerond")
    QApplication.setOrganizationName("Tablerond")
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)  # the main window decides when to quit
    server = None
    if single:
        name = instance_name()
        if handover(name):
            return None
        QLocalServer.removeServer(name)  # a stale socket file after a crash on Unix
        server = QLocalServer()
        server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        server.listen(name)
    prefs = QSettings(str(storage_file("desktop.ini")), QSettings.Format.IniFormat)
    lang = prefs.value("language", "auto")
    lang = languages.system_language() if lang == "auto" else lang
    text = Text(lang)
    app.setStyle(QStyleFactory.create("Fusion"))
    app.setStyleSheet(STYLE)
    apply_theme(prefs.value("theme", "system"))
    apply_zoom(int(prefs.value("zoom", 0, type=int)))
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if text.rtl else Qt.LayoutDirection.LeftToRight)
    app.setWindowIcon(app_icon())

    def no_picker(title, *, file=False):
        raise ValueError("use the dialog")
    backend = Backend(room, picker=no_picker)
    requests = Requests(backend, text)
    changes = ChangeWatcher(room)
    ctx = Context(backend, text, requests, changes)
    window = MainWindow(ctx, prefs)
    if server is not None:
        server.newConnection.connect(lambda: (server.nextPendingConnection(), window.bring_up()))
    ctx.refresh_meta()
    changes.start()
    if detect:
        threading.Thread(target=detect_all, args=(room.touch,), daemon=True).start()

    def close():
        changes.stop()
        room.stop_all()
        backend.close()
        requests.wait(3000)
        if server is not None:
            server.close()
    return app, window, close


def run(room: Room, args) -> int:
    """Create the window and run the event loop until Quit. Returns the exit code."""
    smoke = bool(getattr(args, "window_smoke", False))
    created = create(room, single=not smoke, detect=not smoke)
    if created is None:
        return 0
    app, window, close = created
    window.show()
    if smoke:
        # Packaged build check: every section builds its navigator and the event loop runs.
        def finish():
            names = [s.key for s in window.sections]
            print("window ok: " + ", ".join(names), flush=True)  # no console in windowed builds: the code counts
            window.quitting = True
            app.exit(0 if len(names) >= 4 else 4)
        QTimer.singleShot(2500, finish)
    try:
        return app.exec()
    finally:
        close()
