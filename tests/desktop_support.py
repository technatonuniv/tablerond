"""Shared fixture for desktop client tests: an offscreen Qt window over a temporary room with stand-in
participants. Tests skip when PySide6 cannot be imported (the desktop component is optional); set
TABLEROND_QT to the component's `lib` folder to run them against an installed component."""
import os
import sys
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"))
if os.environ.get("TABLEROND_QT") and os.environ["TABLEROND_QT"] not in sys.path:
    sys.path.insert(0, os.environ["TABLEROND_QT"])

try:
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:  # the optional component is not installed here
    HAVE_QT = False

from test_tablerond import Base

skip = unittest.skipUnless(HAVE_QT, "PySide6 (the desktop component) is not installed")


class DesktopCase(Base):
    """`self.window` and `self.ctx` are a real main window on the test room. `pump(cond)` runs the event loop
    until `cond()` is true (background results arrive through it). `demo = True` builds the window in demo
    mode: stand-in Team connections and the in-memory simulation, never a model call."""

    demo = False

    def setUp(self):
        super().setUp()
        if self.demo:
            from tablerond import config
            config.CFG["demo"] = True
        from PySide6.QtCore import QSettings
        from tablerond import desktop_app
        self.app = QApplication.instance() or QApplication([])
        QSettings(str(desktop_app.storage_file("desktop.ini")), QSettings.Format.IniFormat).clear()
        created = desktop_app.create(self.room, single=False, detect=False)
        self.app, self.window, self._close = created
        self.ctx = self.window.ctx
        self.window.resize(1300, 820)
        self.window.show()
        self.pump(lambda: bool(self.ctx.meta), 5)

    def tearDown(self):
        self.window.quitting = True
        self.window.close()
        self._close()
        self.window.deleteLater()
        self.app.processEvents()
        super().tearDown()

    def pump(self, condition=lambda: False, seconds: float = 3.0) -> bool:
        end = time.time() + seconds
        while time.time() < end:
            self.app.processEvents()
            if condition():
                return True
            time.sleep(0.02)
        self.app.processEvents()
        return condition()

    def section(self, key: str):
        return next(s for s in self.window.sections if s.key == key)
