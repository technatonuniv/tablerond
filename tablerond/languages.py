"""The language allowlist is shared by the UI, prompt builder, guide and export."""
from __future__ import annotations

import json
import locale
import os
import sys
from pathlib import Path
from functools import lru_cache

from . import safeio
from .config import BUNDLED, HOME, IS_WIN, WEB

# BCP 47 tags, self-names for the picker and explicit language instructions for model participants.
LANGUAGES = {
    "en": ("English", "English"), "ru": ("Русский", "Russian"), "ar": ("العربية", "Modern Standard Arabic"),
    "de": ("Deutsch", "German"), "es": ("Español", "Spanish"),
    "fr": ("Français", "French"), "he": ("עברית", "Hebrew"),
    "hi": ("हिन्दी", "Hindi"), "it": ("Italiano", "Italian"),
    "ja": ("日本語", "Japanese"), "ko": ("한국어", "Korean"),
    "nl": ("Nederlands", "Dutch"), "pl": ("Polski", "Polish"), "pt": ("Português", "Portuguese"),
    "tr": ("Türkçe", "Turkish"),
    "uk": ("Українська", "Ukrainian"),
    "zh-Hans": ("简体中文", "Chinese in simplified characters"),
    "zh-Hant": ("繁體中文", "Chinese in traditional characters"),
}
RTL = {"ar", "he"}
# Every pack holds the same keys in these groups: page labels, saved system lines, chat control markers,
# then the Library, Teams and team-demo labels, and the labels of the desktop window.
GROUPS = ("ui", "text", "marks", "library", "team", "teamDemo", "desktop")


def normalize(tag) -> str:
    if not isinstance(tag, str):
        return "en"
    parts = tag.lower().split(".")[0].replace("_", "-").split("-")
    code = {"iw": "he"}.get(parts[0], parts[0])
    if code == "zh":
        if "hans" in parts:
            return "zh-Hans"
        return "zh-Hant" if set(parts) & {"hant", "hk", "tw", "mo"} else "zh-Hans"
    return code if code in LANGUAGES else "en"


def system_language() -> str:
    if IS_WIN:
        try:
            import ctypes
            name = ctypes.create_unicode_buffer(85)
            kernel = ctypes.windll.kernel32
            if kernel.LCIDToLocaleName(kernel.GetUserDefaultUILanguage(), name, len(name), 0):
                return normalize(name.value)
        except (OSError, AttributeError):
            pass
    for var in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        if os.environ.get(var):
            return normalize(os.environ[var].split(":")[0])
    try:
        return normalize(locale.getlocale()[0])
    except ValueError:
        return "en"


@lru_cache(maxsize=len(LANGUAGES))
def pack(code: str) -> dict:
    if code not in LANGUAGES:
        raise ValueError("unsupported language")
    data = json.loads(safeio.read_bytes(WEB / "locales" / (code + ".json"), 600_000, root=WEB))
    if not all(isinstance(data.get(k), dict) for k in GROUPS):
        raise ValueError("invalid translation")
    return data


def guide(code: str) -> str:
    if code not in LANGUAGES:
        raise ValueError("unsupported language")
    text = safeio.read_bytes(HOME / "guides" / (code + ".md"), 200_000, root=HOME).decode("utf-8")
    if BUNDLED:
        command = "Tablerond.exe" if IS_WIN else "./Tablerond-Linux"
        if sys.platform == "darwin":
            command = ("open Tablerond.app --args" if Path(sys.executable).parent.name == "MacOS"
                       else "./Tablerond-macOS.command")
        # A standalone build has no Python: every command in the guide names its own launcher.
        text = text.replace("python run.py --demo --open", command + " --demo").replace("python run.py", command)
    return text
