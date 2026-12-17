"""Chat tools of the desktop window: attachments, the new chat form, the arbiter verdict, tasks from a summary,
work mode (implement, review, keep, apply, drop), export and search. Same routes, payloads and confirmations as
the page (web/app.js renderNew/startChat, web/features.js).
"""
from __future__ import annotations

import base64
import mimetypes
import os
import re
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLineEdit,
                               QListWidget, QListWidgetItem, QPlainTextEdit, QSpinBox, QVBoxLayout, QWidget)

from . import languages
from .desktop_participants import (BUILTIN, api_consent, api_notice, api_rule, base_of, can_choose_cli, edit_cli_path,
                                   edit_profile, found, info_of, model_select, visible_controls)
from .desktop_widgets import (Context, Debounce, Dialog, Document, Fold, Scroll, ask_text, button, card, checkbox,
                              column, combo, confirm, heading, label, mono_font, pick_file, row, save_file, tone,
                              tool, when, who)


ROLE_IDS = ("critic", "architect", "tester", "pragmatist", "security")
TEMPLATES = {"review": ("blind", ("critic", "tester")), "arch": ("discuss", ("architect", "pragmatist")),
             "bug": ("blind", ("tester", "critic")), "feature": ("discuss", ("architect", "pragmatist")),
             "security": ("blind", ("security", "critic"))}
TEXT_EXT = re.compile(r"\.(txt|md|markdown|rst|json|ya?ml|toml|ini|cfg|csv|tsv|log|xml|html?|css|js|mjs|ts|tsx|jsx|py|rb|"
                      r"go|rs|java|kt|cs|c|h|cpp|hpp|sh|ps1|bat|cmd|sql|diff|patch)$", re.I)
IMAGES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
          ".webp": "image/webp"}


# --- attachments -----------------------------------------------------------------------------------------------

def read_attachment_file(ctx: Context, path: str) -> dict:
    """A local file as the page's attachment: an image up to 5 MB, or a text file up to 300 kB. Runs on a worker."""
    file = Path(path)
    size = file.stat().st_size
    mime = IMAGES.get(file.suffix.lower())
    if mime:
        if size > 5_000_000:
            raise ValueError(ctx.t("tooBig", n=file.name))
        return {"kind": "image", "name": file.name,
                "data": f"data:{mime};base64," + base64.b64encode(file.read_bytes()).decode("ascii")}
    guessed = mimetypes.guess_type(file.name)[0] or ""
    if size > 300_000 or not (TEXT_EXT.search(file.name) or guessed.startswith("text/") or not guessed):
        raise ValueError(ctx.t("tooBig", n=file.name))
    return {"kind": "text", "name": file.name, "content": file.read_bytes().decode("utf-8", errors="replace")}


class AttachBar(QWidget):
    """Buttons (file, project file, link) and chips of what will be sent with the next message."""

    def __init__(self, ctx: Context, project: callable, items: list, changed=None, parent=None):
        super().__init__(parent)
        self.ctx, self.project, self.items, self.changed = ctx, project, items, changed
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(tool("clip", ctx.t("attach"), self.add_file))
        layout.addWidget(tool("doc", ctx.t("projectFile"), self.add_project_file))
        layout.addWidget(tool("link", ctx.t("attachUrl"), self.add_url))
        self.chips = QHBoxLayout()
        self.chips.setSpacing(4)
        layout.addLayout(self.chips)
        layout.addStretch(1)
        self.render()

    def render(self) -> None:
        while self.chips.count():
            widget = self.chips.takeAt(0).widget()
            if widget:
                widget.deleteLater()
        for item in list(self.items):
            chip = button(item.get("path") or item["name"], None,
                          icon_name={"url": "link", "page": "link", "file": "doc"}.get(item["kind"], "clip"),
                          tip=self.ctx.t("remove") + ": " + item["name"])
            chip.setFlat(True)
            chip.clicked.connect(lambda _=False, i=item: self.remove(i))
            self.chips.addWidget(chip)
        if self.changed:
            self.changed()

    def remove(self, item: dict) -> None:
        if item in self.items:
            self.items.remove(item)
        self.render()

    def add_file(self) -> None:
        path = pick_file(self, self.ctx.t("attach"))
        if path:
            self.ctx.run(lambda: read_attachment_file(self.ctx, path), lambda a: (self.items.append(a), self.render()),
                         owner=self)

    def add_url(self) -> None:
        url = ask_text(self, self.ctx.t("attachUrl"), self.ctx.t("urlPrompt"), ok=self.ctx.dt("ok"))
        if url and re.match(r"^https?://", url, re.I):
            self.items.append({"kind": "url", "name": url, "url": url})
            self.render()

    def add_project_file(self) -> None:
        pid = self.project()
        if pid:
            pick_project_file(self.ctx, self, pid, self.items, self.render)


def pick_project_file(ctx: Context, parent, pid: str, items: list, changed) -> None:
    dialog = Dialog(parent, ctx.t("filesTitle"), width=560)
    field = QLineEdit()
    field.setPlaceholderText(ctx.t("filesPh"))
    found_list = QListWidget()
    found_list.setMinimumHeight(320)
    dialog.body.addWidget(field)
    dialog.body.addWidget(found_list, 1)
    dialog.buttons(None)

    def show(result):
        found_list.clear()
        for path in result.get("files") or []:
            found_list.addItem(path)
        if not result.get("files"):
            item = QListWidgetItem(ctx.t("filesNone"))
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            found_list.addItem(item)

    def load():
        ctx.call("/api/files", {"project": pid, "q": field.text()}, show, owner=dialog, slot="files", method="GET")

    def pick(item):
        path = item.text()
        if not item.flags() & Qt.ItemFlag.ItemIsEnabled:
            return
        if not any(a.get("path") == path for a in items):
            items.append({"kind": "file", "project": pid, "name": path, "path": path})
            changed()
        ctx.toast(ctx.t("fileAdded", p=path))
    debounce = Debounce(load, 200, dialog)
    field.textChanged.connect(lambda _: debounce())
    found_list.itemActivated.connect(pick)
    found_list.itemClicked.connect(pick)
    load()
    dialog.exec()


# --- small form helpers -----------------------------------------------------------------------------------------

def segmented(options, value, handler) -> QWidget:
    """A row of checkable buttons where exactly one is on (the page's `seg`)."""
    from PySide6.QtWidgets import QButtonGroup, QPushButton
    box = QWidget()
    layout = QHBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    group = QButtonGroup(box)
    group.setExclusive(True)
    for key, text in options:
        b = QPushButton(text)
        b.setCheckable(True)
        b.setChecked(key == value)
        b.clicked.connect(lambda _=False, k=key: handler(k))
        group.addButton(b)
        layout.addWidget(b)
    layout.addStretch(1)
    return box


def role_select(ctx: Context, parent, value: str, handler) -> QComboBox:
    own = bool(value) and value not in ROLE_IDS
    items = [("", ctx.t("noRole"))] + [(r, ctx.t("role_" + r)) for r in ROLE_IDS]
    if own:
        items.append((value, value[:30] + ("…" if len(value) > 30 else "")))
    items.append(("\0own", ctx.t("ownRole")))
    box = combo(items, value or "")

    def changed(v):
        if v != "\0own":
            handler(v)
            return
        text = ask_text(parent, ctx.t("role"), ctx.t("rolePrompt"), value if own else "", ok=ctx.dt("ok"))
        handler(text.strip()[:300] if text and text.strip() else value or "")
    box.currentIndexChanged.connect(lambda _: changed(box.currentData()))
    return box


class Budget(QWidget):
    """Token and dollar limits of a chat; 0 means no limit."""

    def __init__(self, ctx: Context, value: dict | None, handler, parent=None):
        super().__init__(parent)
        b = {"tokens": 0, "usd": 0, **(value or {})}
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.tokens = QSpinBox()
        self.tokens.setRange(0, 2_000_000_000)
        self.tokens.setSingleStep(10000)
        self.tokens.setSpecialValueText("∞")
        self.tokens.setValue(int(b["tokens"] or 0))
        self.usd = QDoubleSpinBox()
        self.usd.setRange(0, 1_000_000)
        self.usd.setDecimals(6)
        self.usd.setSpecialValueText("∞")
        self.usd.setValue(float(b["usd"] or 0))
        layout.addWidget(self.tokens)
        layout.addWidget(label(ctx.t("tokensShort"), wrap=False, muted=True))
        layout.addWidget(label("$", wrap=False, muted=True))
        layout.addWidget(self.usd)
        layout.addStretch(1)
        self.setToolTip(ctx.t("budgetHelp"))
        emit = lambda: handler(self.value())  # noqa: E731
        self.tokens.editingFinished.connect(emit)
        self.usd.editingFinished.connect(emit)

    def value(self) -> dict:
        return {"tokens": self.tokens.value(), "usd": self.usd.value()}


def usd_text(value) -> str:
    text = f"{float(value or 0):.12f}"
    return re.sub(r"(\.\d{2,}?)0+$", r"\1", text)


def spent_text(ctx: Context, spent: dict | None) -> str:
    from .desktop_widgets import tokens
    s = spent or {}
    return ctx.t("spentVal", tokens=tokens(s.get("tokens") or 0), usd=usd_text(s.get("usd")))


def language_options(ctx: Context) -> list[tuple[str, str]]:
    return [(code, name) for code, (name, _) in languages.LANGUAGES.items()]


def decision_pattern(meta: dict) -> re.Pattern:
    terms = "|".join(re.escape(v) for v in (meta.get("decisions") or ["DECISION", "РЕШЕНИЕ"]))
    pad = r"[^\S\r\n\u2028\u2029]*"
    return re.compile("^" + pad + r"(?:[-*]" + pad + r")?\**(?:" + terms + r")\**" + pad + "[:：]" + pad + r"(\S.*)$",
                      re.I | re.M)


# --- new chat --------------------------------------------------------------------------------------------------------

class NewChatDoc(Document):
    """The form of a new chat: project, topic with attachments, mode and participants first; the rest in a fold."""

    def __init__(self, ctx: Context, drafts, project: str = ""):
        super().__init__(ctx, "new")
        self.drafts = drafts
        self.form = {"project": project, "attachments": {}, "roles": {}, "seatChoices": {}}
        self.tree: dict = {"projects": []}
        self.scroll = Scroll(self, margins=16)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.scroll)
        self.topic: QPlainTextEdit | None = None
        ctx.meta_changed.connect(self._meta)
        self.reload()

    def title(self) -> str:
        return self.ctx.dt("chat.newTitle")

    def icon_name(self) -> str:
        return "plus"

    def _meta(self, _meta) -> None:
        if not self.topic or not self.topic.hasFocus():
            self.render()

    def reload(self) -> None:
        self.ctx.call("/api/tree", {}, self._tree, owner=self, slot="new-tree", method="GET")

    def _tree(self, tree: dict) -> None:
        self.tree = tree
        self.render()

    def set_project(self, pid: str) -> None:
        self.form["project"] = pid
        self.render()

    def activated(self) -> None:
        if self.topic:
            self.topic.setFocus()

    # The form keeps its own state; render() rebuilds the widgets from it.
    def render(self) -> None:
        ctx, f = self.ctx, self.form
        projects = self.tree.get("projects") or []
        focus_topic = bool(self.topic and self.topic.hasFocus())
        self.scroll.clear()
        self.topic = None
        if not projects:
            self.scroll.add(self.no_projects())
            self.scroll.finish()
            return
        if not any(p["id"] == f["project"] for p in projects):
            f["project"] = ctx.settings.value("project", projects[0]["id"]) if ctx.settings else projects[0]["id"]
            if not any(p["id"] == f["project"] for p in projects):
                f["project"] = projects[0]["id"]
        pid = f["project"]
        if f.get("draftProject") != pid:
            if f.get("draftProject") and f.get("members"):
                f["members"] = [a for a in f["members"] if not info_of(ctx, a).get("api")]
            f["draftProject"] = pid
            f["topic"] = self.drafts.get("new/" + pid)
            f["changes"] = None
            f["roles"], f["seatChoices"] = {}, {}
        d = ctx.meta.get("defaults") or {}
        order = list(ctx.meta.get("order") or BUILTIN)
        scanning = (ctx.last_poll or {}).get("scanning", ctx.meta.get("scanning"))
        f.setdefault("mode", d.get("mode") or "discuss")
        members = f.get("members")
        if members is None:
            members = [a for a in (d.get("members") or BUILTIN) if not info_of(ctx, a).get("api")]
        members = [a for a in members if base_of(a) in order]
        if not scanning and not f.get("selected"):
            members = [a for a in members if found(ctx, a)]
        f["members"] = members
        if not f.get("modeChosen") and len(members) == 1 and f["mode"] != "ask":
            f["previousMode"], f["mode"] = f["mode"], "ask"
        elif len(members) > 1 and f.get("previousMode") and not f.get("modeChosen"):
            f["mode"], f["previousMode"] = f["previousMode"], None
        if f.get("first") not in members:
            f["first"] = d.get("first") if d.get("first") in members else (members[0] if members else None)
        f.setdefault("max_run", d.get("max_run") or 10)
        f.setdefault("lang", ctx.text.lang)
        f.setdefault("web", bool(d.get("web")))
        f.setdefault("brief", bool(d.get("brief")))

        self.scroll.add(label(ctx.t("newLead"), muted=True))
        if ctx.meta.get("demo"):
            self.scroll.add(card(label(ctx.t("demoPrivacy"))))
        elif not (ctx.settings and ctx.settings.value("privacySeen", False, type=bool)):
            def seen():
                ctx.settings.setValue("privacySeen", True)
                self.render()
            self.scroll.add(card(row(label(ctx.t("privacy")), "stretch", tool("check", ctx.t("gotIt"), seen))))
        form = QFormLayout()
        form_box = QWidget()
        form_box.setLayout(form)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        project = combo([(p["id"], p["name"]) for p in projects], pid, lambda v: self.set_project(v))
        for i, p in enumerate(projects):
            project.setItemData(i, p["path"], Qt.ItemDataRole.ToolTipRole)
        form.addRow(ctx.t("project"), row(project, tool("plus", ctx.t("addProject"), self.add_project), stretch=False))
        self.scroll.add(form_box)

        topic_head = row(heading(ctx.t("topic"), 3), "stretch", label(ctx.t("template"), wrap=False, muted=True),
                         self.template_select())
        self.scroll.add(topic_head)
        self.topic = QPlainTextEdit(f.get("topic") or "")
        self.topic.setPlaceholderText(ctx.t("topicPh"))
        self.topic.setMinimumHeight(120)
        self.topic.textChanged.connect(self._topic_changed)
        self.scroll.add(self.topic)
        items = f["attachments"].setdefault(pid, [])
        attach = AttachBar(ctx, lambda: self.form["project"], items)
        self.scroll.add(attach)
        changes = f.get("changes")
        if changes:
            label_text = ctx.t("changesChip", r=f"{changes['base']} → {changes.get('head') or ctx.t('workingTree')}"
                               if changes.get("base") else ctx.t("uncommitted"))
            chip = button(label_text, None, icon_name="branch", tip=ctx.t("remove"))
            chip.clicked.connect(lambda: (f.update(changes=None), self.render()))
            self.scroll.add(row(chip))
        else:
            self.scroll.add(row(button(ctx.t("changesPick"), self.pick_changes, icon_name="branch")))

        self.scroll.add(heading(ctx.t("mode"), 3))
        self.scroll.add(segmented([(m, ctx.t("mode_" + m)) for m in ("discuss", "blind", "ask")], f["mode"],
                                  lambda v: (f.update(mode=v, modeChosen=True), self.render())))
        self.scroll.add(label(ctx.t("modeHelp_" + f["mode"]), muted=True))

        self.scroll.add(row(heading(ctx.t("members"), 3), "stretch",
                            button(ctx.t("rolesButton"), lambda: (f.update(moreSeats=not f.get("moreSeats")),
                                                                  self.render())),
                            button(ctx.t("apiAdd"), lambda: edit_profile(ctx, self))))
        self.scroll.add(self.seats(order, scanning))
        sharing = self.access_summary()
        if sharing:
            self.scroll.add(sharing)

        more = QWidget()
        more_form = QFormLayout(more)
        if f["mode"] == "discuss" and len(members) > 1:
            more_form.addRow(ctx.t("firstSpeaker"), combo([(a, who(ctx, a)) for a in members], f["first"],
                                                          lambda v: f.update(first=v)))
        if f["mode"] != "ask":
            pause = QSpinBox()
            pause.setRange(1, 100)
            pause.setValue(int(f["max_run"]))
            pause.setSuffix(" " + ctx.t("replies"))
            pause.valueChanged.connect(lambda v: f.update(max_run=v))
            more_form.addRow(ctx.t("autoPause"), pause)
        more_form.addRow(ctx.t("discussionLang"), combo(language_options(ctx), f["lang"], lambda v: f.update(lang=v)))
        web = checkbox(ctx.t("web"), f["web"], lambda on: f.update(web=on))
        web.setToolTip(ctx.t("webHelp"))
        brief = checkbox(ctx.t("brief"), f["brief"], lambda on: f.update(brief=on))
        brief.setToolTip(ctx.t("briefHelp"))
        more_form.addRow("", web)
        more_form.addRow("", brief)
        more_form.addRow(ctx.t("budget"), Budget(ctx, f.get("budget"), lambda v: f.update(budget=v)))
        more_form.addRow("", label(ctx.t("budgetHelp"), muted=True))
        fold = Fold(ctx.t("advancedChat"), more, open=bool(f.get("advanced")))
        fold.head.toggled.connect(lambda on: f.update(advanced=on))
        self.scroll.add(fold)

        problems = self.problems(members, f["mode"], scanning)
        if problems:
            warn = label(problems)
            warn.setStyleSheet("color: #b26a00")
            self.scroll.add(warn)
        self.start = button(ctx.t("start"), self.start_chat, primary=True)
        self.scroll.add(row(self.start, label(ctx.t("ctrlEnter"), wrap=False, muted=True)))
        self.scroll.finish()
        if focus_topic:
            self.topic.setFocus()
            cursor = self.topic.textCursor()
            cursor.movePosition(cursor.MoveOperation.End)
            self.topic.setTextCursor(cursor)

    def keyPressEvent(self, event):  # noqa: N802 (Qt name)
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.start_chat()
            return
        super().keyPressEvent(event)

    def _topic_changed(self) -> None:
        text = self.topic.toPlainText()
        self.form["topic"] = text
        self.drafts.set("new/" + self.form["project"], text)

    def template_select(self) -> QComboBox:
        ctx, f = self.ctx, self.form
        box = combo([("", ctx.t("tplNone"))] + [(k, ctx.t("tpl_" + k)) for k in TEMPLATES], "")

        def chosen(key):
            if key not in TEMPLATES:
                return
            mode, roles = TEMPLATES[key]
            if not (f.get("topic") or "").strip() or confirm(self, ctx.t("tplReplace")):
                f["topic"] = ctx.t("tplTopic_" + key)
                self.drafts.set("new/" + f["project"], f["topic"])
            f.update(mode=mode, modeChosen=True, roles={m: roles[i % len(roles)] for i, m in enumerate(f["members"])})
            self.render()
        box.currentIndexChanged.connect(lambda _: chosen(box.currentData()))
        return box

    def seats(self, order, scanning) -> QWidget:
        ctx, f = self.ctx, self.form
        box = column(spacing=2)
        layout = box.layout()
        for seat in list(f["seatChoices"]):
            if seat not in f["members"]:
                del f["seatChoices"][seat]

        def toggle(a, on):
            f["selected"] = True
            f["members"] = [*f["members"], a] if on else [x for x in f["members"] if x != a and base_of(x) != a]
            self.render()

        def set_role(seat, role):
            if role:
                f["roles"][seat] = role
            else:
                f["roles"].pop(seat, None)
            self.render()
        for a in order:
            info = info_of(ctx, a)
            on = a in f["members"]
            check = QCheckBox(who(ctx, a))
            check.setChecked(on)
            check.setEnabled(on or found(ctx, a) or bool(scanning))
            check.setStyleSheet(f"QCheckBox {{ color: {tone(ctx, a)}; font-weight: 600; }}")
            check.toggled.connect(lambda v, a=a: toggle(a, v))
            parts = [check]
            if info.get("api"):
                parts.append(label("API · " + str(info.get("model") or ""), wrap=False, muted=True))
            if info.get("custom") and not info.get("verified"):
                parts.append(label(ctx.t("unverified"), wrap=False, muted=True))
            if not info.get("api") and not info.get("found") and not scanning and can_choose_cli(ctx, a):
                parts.append(tool("folder", ctx.t("cliPath") + " · " + who(ctx, a),
                                  lambda a=a: edit_cli_path(ctx, self, a, self.render)))
            if info.get("api") and not info.get("found"):
                parts.append(button(ctx.t("apiUnlock"), lambda i=info: edit_profile(ctx, self, i)))
            if on and (f.get("moreSeats") or f["roles"].get(a)):
                parts.append(role_select(ctx, self, f["roles"].get(a, ""), lambda r, a=a: set_role(a, r)))
            if on and f.get("moreSeats"):
                spare = next((f"{a}~{n}" for n in range(2, 10) if f"{a}~{n}" not in f["members"]), None)
                if spare:
                    parts.append(tool("plus", ctx.t("addSeat", who=who(ctx, a)),
                                      lambda s=spare: (f["members"].append(s), self.render())))
            layout.addWidget(row(*parts))
            for seat in [m for m in f["members"] if m != a and base_of(m) == a]:
                sub = [label("    " + who(ctx, seat), wrap=False),
                       role_select(ctx, self, f["roles"].get(seat, ""), lambda r, s=seat: set_role(s, r)),
                       tool("x", ctx.t("removeSeat"), lambda s=seat: self.remove_seat(s))]
                if not info.get("api") and info.get("has_model"):
                    cfg = self.seat_agents([seat])[seat]

                    def patch(p, s=seat):
                        f["seatChoices"][s] = {**f["seatChoices"].get(s, {}), **p}
                        self.render()
                    sub.append(label(ctx.t("model"), wrap=False, muted=True))
                    sub.append(model_select(ctx, self, info, cfg, patch))
                layout.addWidget(row(*sub))
        return box

    def remove_seat(self, seat: str) -> None:
        f = self.form
        f["members"] = [x for x in f["members"] if x != seat]
        f["roles"].pop(seat, None)
        f["seatChoices"].pop(seat, None)
        self.render()

    def seat_agents(self, members) -> dict:
        defaults = (self.ctx.meta.get("defaults") or {}).get("agents") or {}
        return {m: {**(defaults.get(base_of(m)) or {}), **(self.form["seatChoices"].get(m) or {})} for m in members}

    def access_summary(self) -> QWidget | None:
        ctx = self.ctx
        from .desktop_participants import api_label, api_scope, edit_access
        profiles = [info_of(ctx, i) for i in dict.fromkeys(base_of(m) for m in self.form["members"])
                    if info_of(ctx, i).get("api")]
        if not profiles:
            return None
        lines = [label(ctx.t("sharing"), bold=True)]
        for p in profiles:
            rule = api_rule(ctx, self.form["project"], p["id"])
            lines.append(row(label(f"{p.get('name')} · {api_scope(ctx, rule)}"), "stretch",
                             button(ctx.t("level_" + rule["level"]), lambda p=p: edit_access(ctx, self, p,
                                                                                             self.form["project"]),
                                    icon_name="edit")))
        return card(*lines)

    def problems(self, members, mode, scanning) -> str:
        ctx = self.ctx
        if not members:
            return ctx.t("needOne")
        if mode != "ask" and len(members) < 2:
            return ctx.t("needTwo")
        if scanning:
            return ""
        bases = list(dict.fromkeys(base_of(a) for a in members))
        missing = [who(ctx, a) for a in bases if not found(ctx, a)]
        if missing:
            return ctx.t("agentsMissing", list=", ".join(missing))
        auth = (ctx.last_poll or {}).get("auth") or {}
        out = [who(ctx, a) for a in bases if (auth.get(a) or {}).get("ok") is False]
        return ctx.t("agentsSignedOut", list=", ".join(out)) if out else ""

    def pick_changes(self) -> None:
        ctx, f = self.ctx, self.form
        project = f["project"]

        def show(info):
            if not info.get("repo"):
                ctx.toast(ctx.t("notRepo"))
                return
            dialog = Dialog(self, ctx.t("changes"))
            dialog.body.addWidget(label(ctx.t("changesLead"), muted=True))
            form = dialog.form()
            refs = [(b, b) for b in info.get("branches") or []] + \
                [(c["sha"], f"{c['sha']} {c['subject']}"[:70]) for c in info.get("commits") or []]
            base = combo([("", ctx.t("uncommitted"))] + refs, "")
            head = combo([("", ctx.t("workingTree"))] + [(b, b) for b in info.get("branches") or []], "")
            head.setEnabled(False)
            base.currentIndexChanged.connect(lambda _: (head.setEnabled(bool(base.currentData())),
                                                        head.setCurrentIndex(0) if not base.currentData() else None))
            form.addRow(ctx.t("base"), base)
            form.addRow(ctx.t("head"), head)
            dialog.buttons(ctx.t("use"))
            if dialog.exec() and f["project"] == project:
                f["changes"] = {"base": base.currentData(), "head": head.currentData()}
                self.render()
        ctx.call("/api/git", {"project": project}, show, owner=self, method="GET")

    def add_project(self) -> None:
        add_project_dialog(self.ctx, self, lambda pid: (self.form.update(project=pid), self.reload()))

    def no_projects(self) -> QWidget:
        ctx = self.ctx
        field = QLineEdit()
        field.setPlaceholderText(ctx.t("pathPh", ex="C:\\code\\my-app" if ctx.meta.get("platform") == "win32" else
                                        "~/code/my-app"))
        error = label("")
        error.setStyleSheet("color: #c62828")

        def add(path):
            ctx.call("/api/projects/add", {"path": path},
                     lambda r: (self.form.update(project=r["project"]["id"]), self.reload()),
                     lambda e: error.setText(ctx.error_text(e)))

        def browse():
            from .desktop_widgets import pick_folder
            path = pick_folder(self, ctx.t("addProject"))
            if path:
                add(path)
        field.returnPressed.connect(lambda: add(field.text()))
        return card(heading(ctx.t("noProjects"), 2), label(ctx.t("noProjectsLead")),
                    row(field, button(ctx.t("browse"), browse), button(ctx.t("add"), lambda: add(field.text()),
                                                                       primary=True), stretch=False), error)

    def start_chat(self) -> None:
        ctx, f = self.ctx, self.form
        if not self.topic:
            return
        topic = (f.get("topic") or "").strip()
        if not topic:
            self.topic.setFocus()
            return
        members = list(f["members"])
        if not members:
            ctx.toast(ctx.t("needOne"))
            return
        if f["mode"] != "ask" and len(members) < 2:
            ctx.toast(ctx.t("needTwo"))
            return
        if len(members) > 8:
            ctx.toast(ctx.t("apiEight"))
            return
        profiles = [info_of(ctx, i) for i in dict.fromkeys(base_of(m) for m in members) if info_of(ctx, i).get("api")]
        if any(not p.get("found") for p in profiles):
            ctx.toast(ctx.t("apiNeedKey"))
            return
        consent = api_consent(ctx, f["project"], members)
        if not ctx.meta.get("demo") and consent and not confirm(self, api_notice(ctx, f["project"], list(consent)) +
                                                                "\n\n" + ctx.t("apiConfirm")):
            return
        pid = f["project"]
        attachments = list(f["attachments"].get(pid, []))
        self.start.setEnabled(False)
        body = {"api_consent": consent, "project": pid, "topic": f["topic"], "first": f["first"],
                "max_run": f["max_run"], "lang": f["lang"], "mode": f["mode"], "members": members, "web": f["web"],
                "brief": f["brief"], "attachments": attachments, "agents": self.seat_agents(members),
                "roles": f["roles"], "budget": f.get("budget"), "changes": f.get("changes")}

        def done(result):
            if ctx.settings:
                ctx.settings.setValue("project", pid)
            defaults = {"mode": f["mode"], "web": f["web"], "brief": f["brief"]}
            if not profiles:
                defaults["members"] = members  # a project grant never enrolls an API in the next chat by itself
            ctx.call("/api/defaults", defaults, lambda r: ctx.refresh_meta(), lambda e: None)
            if profiles:
                f["members"] = [a for a in members if not info_of(ctx, a).get("api")]
            items = f["attachments"].get(pid, [])
            for a in attachments:
                if a in items:
                    items.remove(a)
            if self.drafts.get("new/" + pid) == f["topic"]:
                self.drafts.set("new/" + pid, "")
            f.update(topic="", changes=None, roles={}, seatChoices={})
            self.start.setEnabled(True)
            self.render()
            from .desktop_chats import ChatDoc
            ctx.open(ChatDoc(ctx, result["chat"], self.drafts))

        def fail(error):
            self.start.setEnabled(True)
            ctx.error(error)
        ctx.call("/api/chats/new", body, done, fail, owner=self)


def add_project_dialog(ctx: Context, parent, done) -> None:
    dialog = Dialog(parent, ctx.t("addProject"))
    dialog.body.addWidget(label(ctx.t("addProjectHint", dir=(ctx.meta.get("defaults") or {}).get("chat_dir")
                                      or ".tablerond"), muted=True))
    field = QLineEdit()
    field.setPlaceholderText(ctx.t("pathPh", ex="C:\\code\\my-app" if ctx.meta.get("platform") == "win32" else
                                    "~/code/my-app"))

    def browse():
        from .desktop_widgets import pick_folder
        path = pick_folder(dialog, ctx.t("addProject"))
        if path:
            field.setText(path)
    dialog.body.addWidget(row(field, button(ctx.t("browse"), browse), stretch=False))
    error = label("")
    error.setStyleSheet("color: #c62828")
    dialog.body.addWidget(error)
    dialog.buttons(ctx.t("add"))
    dialog.box.accepted.disconnect()

    def add():
        ctx.call("/api/projects/add", {"path": field.text().strip()},
                 lambda r: (dialog.accept(), done(r["project"]["id"])),
                 lambda e: error.setText(ctx.error_text(e)), owner=dialog)
    dialog.box.accepted.connect(add)
    dialog.exec()


# --- chat actions -----------------------------------------------------------------------------------------------------

def open_verdict(ctx: Context, parent, chat_key: str, view: dict) -> None:
    order = list(ctx.meta.get("order") or [])
    members = list(view.get("members") or [])
    ids = list(dict.fromkeys(members + [a for a in order if found(ctx, a) or can_choose_cli(ctx, a)]))
    dialog = Dialog(parent, ctx.t("verdictTitle"))
    dialog.body.addWidget(label(ctx.t("verdictLead"), muted=True))
    outsider = next((a for a in ids if a not in members and not info_of(ctx, a).get("api") and found(ctx, a)), None)
    pick = combo([(a, who(ctx, a) + ("" if a in members else " ★")) for a in ids], outsider or (ids[0] if ids else None))
    folder = tool("folder", ctx.t("cliPath"), lambda: edit_cli_path(ctx, dialog, base_of(pick.currentData())))

    def update_folder():
        folder.setVisible(can_choose_cli(ctx, pick.currentData()))
    pick.currentIndexChanged.connect(lambda _: update_folder())
    update_folder()
    form = dialog.form()
    form.addRow(ctx.t("arbiter"), row(pick, folder, stretch=False))
    dialog.buttons(ctx.t("askArbiter"))
    dialog.box.accepted.disconnect()
    project = chat_key.split("/", 1)[0]

    def ask():
        seat = pick.currentData()
        ident = base_of(seat)
        if can_choose_cli(ctx, ident) and not found(ctx, ident):
            edit_cli_path(ctx, dialog, ident)
            return
        rule = api_rule(ctx, project, ident)
        needs = bool(info_of(ctx, ident).get("api") and not ctx.meta.get("demo") and rule["level"] == "chat" and
                     (view.get("api_approved") or {}).get(ident) != rule["revision"])
        if needs and not confirm(dialog, api_notice(ctx, project, [seat]) + "\n\n" + ctx.t("apiVerdict")):
            return
        ctx.call("/api/chat/verdict", {"chat": chat_key, "agent": seat, "consent": rule["revision"] if needs else ""},
                 lambda r: dialog.accept(), owner=dialog)
    dialog.box.accepted.connect(ask)
    dialog.exec()


def open_tasks(ctx: Context, parent, chat_key: str) -> None:
    def show(result):
        tasks = result.get("tasks") or []
        if not tasks:
            ctx.toast(ctx.t("noTasks"))
            return
        dialog = Dialog(parent, ctx.t("tasksTitle"), width=600)
        dialog.body.addWidget(label(ctx.t("tasksLead"), muted=True))
        page = Scroll(dialog)
        boxes = []
        for task in tasks:
            box = QCheckBox(task)
            box.setChecked(True)
            boxes.append((task, box))
            page.add(box)
        page.finish()
        page.setMinimumHeight(260)
        dialog.body.addWidget(page, 1)
        if not result.get("gh"):
            dialog.body.addWidget(label(ctx.t("noGh"), muted=True))
        picked = lambda: [t for t, b in boxes if b.isChecked()]  # noqa: E731
        plan = dialog.box.addButton(ctx.t("savePlan"), dialog.box.ButtonRole.ActionRole)
        issues = dialog.buttons(ctx.t("createIssues"))
        issues.setEnabled(bool(result.get("gh")))
        dialog.box.accepted.disconnect()

        def save_plan():
            overwrite = bool(result.get("plan_exists")) and confirm(dialog, ctx.t("planExists"))
            if result.get("plan_exists") and not overwrite:
                return
            ctx.call("/api/chat/plan", {"chat": chat_key, "tasks": picked(), "overwrite": overwrite},
                     lambda r: (ctx.toast(ctx.t("planSaved", p=r["path"]), 6000), dialog.accept()))

        def create():
            chosen = picked()
            if not confirm(dialog, ctx.t("issuesConfirm", n=len(chosen))):
                return

            def done(r):
                ok = [i for i in r.get("issues") or [] if i.get("url")]
                error = next((i.get("error") for i in r.get("issues") or [] if i.get("error")), "")
                ctx.toast(ctx.t("issuesDone", n=len(ok), all=len(chosen)) + (" " + error if len(ok) < len(chosen) else ""),
                          9000)
                dialog.accept()
            ctx.call("/api/chat/issues", {"chat": chat_key, "tasks": chosen}, done)
        plan.clicked.connect(save_plan)
        dialog.box.accepted.connect(create)
        dialog.exec()
    ctx.call("/api/tasks", {"chat": chat_key}, show, method="GET")


def open_implement(ctx: Context, parent, chat_key: str, view: dict) -> None:
    workers = [m for m in view.get("members") or [] if base_of(m) in BUILTIN]
    dialog = Dialog(parent, ctx.t("implementTitle"))
    dialog.body.addWidget(label(ctx.t("implementLead"), muted=True))
    pick = combo([(a, who(ctx, a)) for a in workers])
    form = dialog.form()
    form.addRow(ctx.t("implementer"), row(pick, tool("folder", ctx.t("cliPath"),
                                                     lambda: edit_cli_path(ctx, dialog, base_of(pick.currentData()))),
                                          stretch=False))
    note = QPlainTextEdit()
    note.setPlaceholderText(ctx.t("workNote"))
    note.setFixedHeight(80)
    dialog.body.addWidget(note)
    dialog.buttons(ctx.t("implementStart"))
    dialog.box.accepted.disconnect()

    def start():
        seat = pick.currentData()
        if can_choose_cli(ctx, seat) and not found(ctx, seat):
            edit_cli_path(ctx, dialog, base_of(seat))
            return
        ctx.call("/api/chat/work", {"chat": chat_key, "agent": seat, "note": note.toPlainText()},
                 lambda r: dialog.accept(), owner=dialog)
    dialog.box.accepted.connect(start)
    dialog.exec()


def resolve_work(ctx: Context, parent, chat_key: str, work: dict, action: str, done=None) -> None:
    if action == "drop" and not confirm(parent, ctx.t("workDropConfirm", b=work.get("branch")), danger=True):
        return
    ctx.call("/api/chat/work/resolve", {"chat": chat_key, "action": action,
                                        "review": work.get("review") or work.get("discard")},
             lambda r: done and done(), lambda e: ctx.error(e))


def review_changes(ctx: Context, parent, chat_key: str, work: dict, action: str, current) -> None:
    """Show exactly the patch that keep/apply would use (same review token as the page), then confirm."""
    def show(result):
        data = result[0]
        view = current()
        if not view or (view.get("work") or {}).get("review") != work.get("review"):
            ctx.toast(ctx.t("previewExpired"))
            return
        try:
            text = visible_controls(data.decode("utf-8"))
        except UnicodeDecodeError:
            text = None  # a lossy decoder could show two different patches the same way
        dialog = Dialog(parent, ctx.t("reviewChanges"), width=760)
        dialog.resize(860, 640)
        download = dialog.box.addButton(ctx.t("downloadDiff"), dialog.box.ButtonRole.ActionRole)
        download.clicked.connect(lambda: save_bytes(ctx, dialog, "work.diff", data))
        if text is None:
            dialog.body.addWidget(label(ctx.tt("invalidPatch")))
            dialog.buttons(None)
            dialog.exec()
            return
        dialog.body.addWidget(label(ctx.t("workBranch", b=work.get("branch"))))
        patch = QPlainTextEdit(text)
        patch.setReadOnly(True)
        patch.setFont(mono_font())
        patch.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        dialog.body.addWidget(patch, 1)
        dialog.buttons(ctx.t("workApply" if action == "apply" else "workKeep"))
        dialog.box.accepted.disconnect()

        def submit():
            if action == "apply" and not confirm(dialog, ctx.t("workApplyConfirm")):
                return
            resolve_work(ctx, dialog, chat_key, work, action, dialog.accept)
        dialog.box.accepted.connect(submit)
        dialog.exec()
    ctx.run(lambda: ctx.backend.export_chat({"chat": chat_key, "fmt": "work", "review": work.get("review", "")}),
            show, owner=parent)


def save_bytes(ctx: Context, parent, name: str, data: bytes) -> None:
    """Write bytes only where the owner chose; nothing is opened afterwards."""
    path = save_file(parent, ctx.dt("chat.saveAs"), name)
    if path:
        ctx.run(lambda: write_whole(Path(path), data), lambda _: ctx.toast(path, 4000), owner=parent)


def write_whole(path: Path, data: bytes) -> None:
    """Write next to the target and replace it in one step: the chosen file is never seen half-written, and
    an interrupted save leaves the previous file as it was."""
    part = path.with_name("." + path.name + ".part")
    try:
        part.write_bytes(data)
        os.replace(part, path)
    except BaseException:
        part.unlink(missing_ok=True)
        raise


def export_chat(ctx: Context, parent, chat_key: str, fmt: str) -> None:
    ctx.run(lambda: ctx.backend.export_chat({"chat": chat_key, "fmt": fmt}),
            lambda r: save_bytes(ctx, parent, r[2], r[0]), owner=parent)


# --- search -------------------------------------------------------------------------------------------------------------

def highlighted(text: str, query: str) -> QWidget:
    """The snippet with the query words marked. The text is escaped first, so content never becomes markup."""
    import html
    words = [w for w in query.lower().split() if w][:8]
    if words:
        # Matches are found in the original text and every piece is escaped on its own, so a query word can
        # never land inside an entity such as &amp;.
        pattern = re.compile("|".join(re.escape(w) for w in words), re.I)
        parts, at = [], 0
        for m in pattern.finditer(text):
            parts += [html.escape(text[at:m.start()]), "<b><u>", html.escape(m.group(0)), "</u></b>"]
            at = m.end()
        escaped = "".join(parts) + html.escape(text[at:])
    else:
        escaped = html.escape(text)
    widget = label("")
    widget.setTextFormat(Qt.TextFormat.RichText)
    widget.setText(escaped)
    return widget


class SearchDoc(Document):
    """Messages of every chat that contain all words of the query; a click opens the chat at that message."""

    def __init__(self, ctx: Context, query: str, drafts):
        super().__init__(ctx, "search:" + query)
        self.query, self.drafts = query, drafts
        self.scroll = Scroll(self, margins=16)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.scroll)
        ctx.call("/api/search", {"q": query}, self.render, owner=self, slot="search", method="GET")

    def title(self) -> str:
        return self.ctx.t("searchTitle", q=self.query)

    def icon_name(self) -> str:
        return "search"

    def render(self, result: dict) -> None:
        ctx = self.ctx
        self.scroll.clear()
        library = next((s for s in getattr(ctx.window, "sections", []) if s.key == "library"), None)
        if library and hasattr(library, "search"):
            self.scroll.add(row(button(ctx.dt("chat.searchLibrary"), lambda: library.search(self.query),
                                       icon_name="library")))
        hits = result.get("hits") or []
        if not hits:
            self.scroll.add(label(ctx.t("noHits"), muted=True))
        for hit in hits:
            open_hit = button(hit.get("title") or "", None)
            open_hit.setFlat(True)
            open_hit.setStyleSheet("text-align: left; font-weight: 600;")
            open_hit.clicked.connect(lambda _=False, h=hit: self.open_hit(h))
            meta = label(f"{hit.get('project')} · {who(ctx, hit.get('who'))} · {when(ctx, hit['t']) if hit.get('t') else ''}",
                         muted=True)
            self.scroll.add(card(open_hit, meta, highlighted(hit.get("snippet") or "", self.query)))
        self.scroll.finish()

    def open_hit(self, hit: dict) -> None:
        from .desktop_chats import ChatDoc
        doc = self.ctx.find("chat:" + hit["key"]) or ChatDoc(self.ctx, hit["key"], self.drafts)
        self.ctx.open(doc)
        doc.focus_message(hit.get("id"))
