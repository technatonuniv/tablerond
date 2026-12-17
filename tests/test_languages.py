"""Every advertised language must be usable offline, including its guide and chat control markers."""
import json
import re
import unittest

from tablerond import config, i18n, languages, outputs
from tablerond.chat import Chat
from tablerond.server import routes
from test_tablerond import Base


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate locale key")
    return dict(pairs)


# The chapter names in file order (desktop_widgets.GUIDE_CHAPTERS, web/guide.js); kept here so the test runs
# without Qt.
GUIDE_CHAPTERS = ("start", "window", "providers", "sharing", "talk", "files", "costs", "tasks", "work", "teams",
                  "records", "library", "components", "history", "help")


def strings(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)
    elif isinstance(value, str):
        yield value.strip()


def fields(s):
    return sorted(re.findall(r"\{(\w+)\}", s))


class LanguagePacks(unittest.TestCase):
    def test_allowed_locales_and_fallbacks(self):
        expected = set("en ru es pt fr it uk pl de nl tr ar he hi ja ko zh-Hans zh-Hant".split())
        self.assertEqual(set(languages.LANGUAGES), expected)
        self.assertEqual(set(i18n.MARKS), expected)
        self.assertEqual(set(i18n.RULES), expected)
        self.assertEqual({p.stem for p in (config.WEB / "locales").glob("*.json")}, expected)
        self.assertEqual({p.stem for p in (config.HOME / "guides").glob("*.md")}, expected)
        for tag, result in (("zh_TW", "zh-Hant"), ("zh-Hans-HK", "zh-Hans"), ("zh-HK", "zh-Hant"),
                            ("iw-IL", "he"), ("pt-BR", "pt"), ("uk_UA.UTF-8", "uk"), ("ar-EG", "ar"),
                            ("nl-BE", "nl"), ("../bad", "en"), (None, "en")):
            self.assertEqual(languages.normalize(tag), result)
        get, _ = routes(None)
        for route in ("/api/locale", "/api/guide"):
            for value in ("xx", "../../config", "ar.json", "ru/../en", "en:"):
                with self.assertRaises(ValueError):
                    get[route]({"lang": value})

    def test_guide_chapter_names_match_both_clients(self):
        page = (config.WEB / "guide.js").read_text("utf8")
        window = (config.HOME / "tablerond" / "desktop_widgets.py").read_text("utf8")
        for source, start in ((page, "const ids = ["), (window, "GUIDE_CHAPTERS = (")):
            block = source[source.index(start):source.index("]" if start.endswith("[") else ")", source.index(start))]
            self.assertEqual(tuple(re.findall(r"['\"](\w+)['\"]", block)), GUIDE_CHAPTERS)

    def test_all_strings_and_guide_chapters(self):
        base = languages.pack("en")
        for code in languages.LANGUAGES:
            with self.subTest(code=code):
                source = (config.WEB / "locales" / (code + ".json")).read_text("utf8")
                data = json.loads(source, object_pairs_hook=unique)
                self.assertEqual(data.keys(), base.keys())
                for group, items in base.items():
                    self.assertEqual(data[group].keys(), items.keys())
                    for key, english in items.items():
                        value = data[group][key]
                        self.assertTrue(isinstance(value, str) and value.strip(), key)
                        self.assertEqual(fields(english), fields(value), key)
                        self.assertNotIn("\ufffd", value)
                        if group == "text":
                            self.assertTrue(value.format(**dict.fromkeys(fields(english), "sample")))
                doc = languages.guide(code)
                chapters = dict(zip(GUIDE_CHAPTERS, re.split("^## ", doc, flags=re.M)[1:]))
                self.assertEqual(len(re.split("^## ", doc, flags=re.M)), len(GUIDE_CHAPTERS) + 1)
                self.assertIn("UTF-8", chapters["work"])
                self.assertIn("ZIP", chapters["work"])
                for term in ("CLI", "API", "S1", "ZIP"):
                    self.assertIn(term, chapters["teams"])
                self.assertIn("--browser", chapters["window"])
                self.assertIn("--components", chapters["components"])
                labels = set(strings(data))
                for name, chapter in chapters.items():
                    if name == "help":
                        continue  # symptoms, not labels
                    for term in re.findall(r"\*\*(.+?)\*\*", chapter):
                        for part in term.split(" → "):
                            self.assertIn(part, labels, f"{name}: **{term}** is not a label of the interface")
                self.assertTrue(all(len(s.strip().split("\n", 1)) == 2 for s in chapters.values()))
                self.assertIn("python run.py --demo --open", doc)
                self.assertIn(".tablerond/", doc)
                self.assertNotIn("\ufffd", doc)
                self.assertEqual(len(set(data["marks"].values())), 4)

    def test_markers_and_tasks(self):
        for code, marks in i18n.MARKS.items():
            with self.subTest(code=code):
                self.assertTrue(i18n.has_owner_mark(marks["question"] + ": ?"))
                self.assertTrue(i18n.PASS_RE.match(marks["skip"]))
                self.assertTrue(i18n.AGREED_RE.search(marks["agreed"]))
                self.assertTrue(i18n.DECISION_RE.match(marks["decision"] + ": example"))
                heading = languages.pack(code)["ui"]["tasksSection"]
                self.assertIn(heading, i18n.EXTRA[code]["summary"])
                self.assertEqual(outputs.parse_tasks("# A\n- old\n## " + heading + "\n1. example\n## B\n- other"), ["example"])


class LanguageFlow(Base):
    def test_a_standalone_guide_names_its_launcher_not_python(self):
        from unittest import mock
        with mock.patch.object(languages, "BUNDLED", True), mock.patch.object(languages, "IS_WIN", True), \
                mock.patch.object(languages.sys, "platform", "win32"):
            for code in languages.LANGUAGES:
                doc = languages.guide(code)
                self.assertNotIn("python run.py", doc, code)
                self.assertIn("Tablerond.exe --demo", doc, code)
                self.assertIn("Tablerond.exe --components", doc, code)

    def test_guide_prompts_exports_and_loading(self):
        get, _ = routes(self.room)
        for code, marks in i18n.MARKS.items():
            with self.subTest(code=code):
                data = get["/api/locale"]({"lang": code})
                self.assertEqual(data["marks"], marks)
                self.assertEqual(get["/api/guide"]({"lang": code})["text"], languages.guide(code))
                folder = self.room.free_folder(self.pid)
                c = Chat.create(folder, self.project, "Sample", lang=code, members=["codex"], mode="ask",
                                first="codex", max_run=1, agents={})
                prompt = c.turn("codex", "turn", 1)["prompt"]
                for key in ("question", "decision", "agreed", "skip"):
                    self.assertIn(marks[key], prompt)
                self.assertEqual(Chat.load(folder, self.project).lang, code)
                html = outputs.export_html(c)
                self.assertIn(f'<html lang="{code}"', html)
                self.assertEqual('dir="rtl"' in html, code in {"he", "ar"})
