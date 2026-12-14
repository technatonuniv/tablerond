"""Native launcher for the frozen application. The local server and its access checks are shared."""
import ctypes
import os
import queue
import sys
import tempfile
import threading
import tkinter as tk
import webbrowser
from concurrent.futures import Future
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from tablerond import config
from tablerond.__main__ import main
from tablerond.languages import pack, system_language


def restore_search_paths():
    # Keep the bootloader's private libraries out of the system browser, Git and user CLIs.
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetDllDirectoryW(None)
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Tablerond.Desktop")
    elif sys.platform.startswith("linux"):
        original = os.environ.get("LD_LIBRARY_PATH_ORIG")
        if original:
            os.environ["LD_LIBRARY_PATH"] = original
        else:
            os.environ.pop("LD_LIBRARY_PATH", None)
    elif sys.platform == "darwin" and "/usr/bin" in os.environ.get("PATH", "").split(":"):
        os.environ["PATH"] = os.environ.get("PATH", "") + ":/opt/homebrew/bin:/usr/local/bin"


class Desktop:
    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("Tablerond")
        self.root.resizable(False, False)
        self.ui = pack(system_language())["ui"]
        self.requests = queue.Queue(maxsize=1)
        self.icon = tk.PhotoImage(file=str(config.HOME / "launcher.png"))
        self.root.iconphoto(True, self.icon)

    def choose_storage(self):
        if os.environ.get("TABLEROND_HOME") or any(a == "--data" or a.startswith("--data=") for a in sys.argv):
            return
        try:
            with tempfile.TemporaryFile(dir=config.PORTABLE):
                pass
        except OSError:
            folder = filedialog.askdirectory(parent=self.root, title=self.ui["desktopFolder"], mustexist=True)
            if not folder:
                raise SystemExit(0)
            os.environ["TABLEROND_HOME"] = str(Path(folder) / "Tablerond-data")

    def pick(self, title, *, file=False):
        # HTTP handlers run on worker threads. Only the main thread may open a Tk dialog.
        future = Future()
        try:
            self.requests.put_nowait((title, file, future))
        except queue.Full:
            return ""
        return future.result(timeout=900)

    def check_dialogs(self):
        try:
            title, file, future = self.requests.get_nowait()
        except queue.Empty:
            pass
        else:
            try:
                if file:
                    filters = [("CLI", "*.exe *.cmd *.bat")] if os.name == "nt" else []
                    result = filedialog.askopenfilename(parent=self.root, title=title, filetypes=filters)
                else:
                    result = filedialog.askdirectory(parent=self.root, title=title, mustexist=True)
                future.set_result(result or "")
            except tk.TclError:
                future.set_result("")
        self.root.after(150, self.check_dialogs)

    def run(self, page, auto_open):
        def show():
            threading.Thread(target=webbrowser.open, args=(page.as_uri(),), daemon=True).start()

        root = self.root
        frame = ttk.Frame(root, padding=(24, 20))
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, image=self.icon).grid(row=0, column=0, padx=(0, 12))
        ttk.Label(frame, text="Tablerond", font=("TkDefaultFont", 18, "bold")).grid(row=0, column=1, sticky="w")
        ttk.Label(frame, text=config.VERSION).grid(row=0, column=2, sticky="e", padx=(18, 0))
        action = ttk.Button(frame, text=self.ui["desktopOpen"], command=show, padding=(12, 6))
        action.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(16, 0))
        ttk.Button(frame, text=self.ui["desktopQuit"], command=root.quit, padding=(10, 6)).grid(
            row=1, column=2, padx=(10, 0), pady=(16, 0))
        root.bind("<Return>", lambda event: show())
        root.protocol("WM_DELETE_WINDOW", root.quit)
        root.deiconify()
        action.focus_set()
        self.check_dialogs()
        if auto_open:
            root.after(100, show)
        root.mainloop()


if __name__ == "__main__":
    restore_search_paths()
    app = Desktop()
    try:
        app.choose_storage()
        main(desktop=app)
    except (Exception, SystemExit) as exc:
        if isinstance(exc, SystemExit) and not exc.code:
            raise
        messagebox.showerror("Tablerond", str(exc), parent=app.root)
        raise SystemExit(1) from None
    finally:
        app.root.destroy()
