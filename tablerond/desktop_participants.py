"""Participants in the desktop window: CLI and API cards with sign-in, model, effort, limits and usage; API
profiles and their per-project access; consent before API participants read a saved chat; review of API
requests; optional components and CLI release information. The same handlers as the page's participants panel
(web/app.js, web/features.js, web/providers.js, web/updates.js, the component part of web/library.js).
"""
from __future__ import annotations

import json
import re
import time

from PySide6.QtCore import QDateTime, QLocale, Qt, QTimer
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFormLayout, QLineEdit, QPlainTextEdit, QRadioButton, QSpinBox, QVBoxLayout, QWidget)

from .desktop_widgets import (Context, Dialog, Fold, JobWatch, Meter, Progress, Scroll, button, card, checkbox, column,
                              combo, confirm, duration, guide_button, has_focus_inside, heading, label, mono_font,
                              open_external, pick_file, pick_folder, plain_tip, row, size_text, tokens, tone, tool, who)


BUILTIN = ("claude", "codex")


def base_of(seat) -> str:
    return str(seat).split("~")[0]


def info_of(ctx: Context, seat) -> dict:
    return (ctx.meta.get("agents") or {}).get(base_of(seat)) or {}


def found(ctx: Context, seat) -> bool:
    return bool(info_of(ctx, seat).get("found"))


def api_label(ctx: Context, profile: dict) -> str:
    provider = (ctx.meta.get("providers") or {}).get(profile.get("provider"), {})
    return " · ".join(str(x) for x in (provider.get("name"), profile.get("resource"), profile.get("model")) if x)


def api_rule(ctx: Context, project: str | None, ident: str) -> dict:
    return ((ctx.meta.get("api_access") or {}).get(project or "") or {}).get(base_of(ident)) or \
        {"level": "chat", "attachments": False, "git": False, "revision": "default"}


def api_scope(ctx: Context, rule: dict) -> str:
    return " · ".join(x for x in (ctx.t("apiText"), rule.get("attachments") and ctx.t("apiFiles"),
                                  rule.get("git") and ctx.t("apiGit")) if x)


def api_consent(ctx: Context, project: str | None, members) -> dict:
    ids = dict.fromkeys(base_of(m) for m in members)
    return {i: api_rule(ctx, project, i)["revision"] for i in ids
            if info_of(ctx, i).get("api") and api_rule(ctx, project, i)["level"] == "chat"}


def api_notice(ctx: Context, project: str | None, members) -> str:
    ids = dict.fromkeys(base_of(m) for m in members)
    return ctx.t("apiShare") + "\n\n" + "\n\n".join(
        api_label(ctx, info_of(ctx, i)) + "\n" + api_scope(ctx, api_rule(ctx, project, i)) for i in ids)


def profile_error(ctx: Context, error) -> str:
    message = str(error.args[0] if getattr(error, "args", None) else error)
    return ctx.t(message) if re.match(r"^api[A-Z]", message) else ctx.error_text(error)


def window_label(ctx: Context, w: dict) -> str:
    if w.get("minutes") == 300:
        return ctx.t("win300")
    if w.get("minutes") == 10080:
        return ctx.t("win10080")
    if w.get("minutes"):
        return ctx.t("winH", h=round(w["minutes"] / 60))
    return str(w.get("name") or "")


def reset_text(ctx: Context, ts) -> str:
    if not ts:
        return ""
    left = ts - time.time()
    if left <= 0:
        return ""
    if left < 86400:
        return ctx.t("resetsIn", t=duration(ctx, left))
    moment = QDateTime.fromSecsSinceEpoch(int(ts))
    return ctx.t("resetsAt", t=QLocale(ctx.text.lang.replace("-", "_")).toString(moment, "ddd HH:mm"))


def refresh_all(ctx: Context) -> None:
    ctx.refresh_meta()
    ctx.backend.room.touch()  # wakes the change watcher: poll data (auth, logins, quotas) follows


# --- CLI path and model ---------------------------------------------------------------------------------------

def can_choose_cli(ctx: Context, ident) -> bool:
    info = info_of(ctx, ident)
    return bool(info) and not ctx.meta.get("demo") and not info.get("api") and not info.get("needs_stdin") and \
        bool(info.get("custom") or base_of(ident) in BUILTIN)


def with_program(command: str, path: str) -> str:
    args = re.sub(r'^(?:"[^"]*"|\S+)', "", command.lstrip(), count=1)
    return '"' + path + '"' + args


def edit_cli_path(ctx: Context, parent, ident: str, changed=None) -> None:
    info = info_of(ctx, ident)
    dialog = Dialog(parent, who(ctx, ident) + " · " + ctx.t("cliPath"), width=560)
    dialog.body.addWidget(label(ctx.t("cliHint"), muted=True))
    field = QLineEdit(info.get("exe") or ((info.get("candidates") or [{}])[0] or {}).get("exe") or "")
    field.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
    alternatives = [p for p in info.get("candidates") or [] if p.get("version")]
    if len(alternatives) > 1:
        copies = combo([(p["exe"], f"v{p['version']} · {p['exe']}") for p in alternatives], field.text(),
                       lambda v: field.setText(v))
        dialog.body.addWidget(copies)

    def browse():
        path = pick_file(dialog, ctx.t("cliPath"))
        if path:
            field.setText(path)
    dialog.body.addWidget(row(field, tool("folder", ctx.t("browse"), browse), stretch=False))
    error = label("", muted=False)
    error.setStyleSheet("color: #c62828")
    dialog.body.addWidget(error)
    auto = dialog.box.addButton(ctx.t("cliAuto"), dialog.box.ButtonRole.ActionRole)
    use = dialog.buttons(ctx.t("cliUse"))
    use.setAutoDefault(True)

    def apply(automatic: bool):
        if not automatic and not field.text().strip():
            error.setText(ctx.t("cliInvalid"))
            return

        def done(result):
            if result.get("invalid"):
                error.setText(ctx.t("cliInvalid"))
                return
            refresh_all(ctx)
            if changed:
                changed()
            if not result.get("found"):
                ctx.toast(ctx.t("notFound"))
            dialog.accept()
        ctx.call("/api/agents/path", {"agent": base_of(ident), "path": "" if automatic else field.text().strip()},
                 done, lambda e: error.setText(ctx.t("errorPrefix", e=ctx.error_text(e))), owner=dialog)
    auto.clicked.connect(lambda: apply(True))
    dialog.box.accepted.disconnect()
    dialog.box.accepted.connect(lambda: apply(False))
    field.selectAll()
    dialog.exec()


def model_options(ctx: Context, info: dict, current: str) -> list[tuple[str, str]]:
    default = info.get("default_model")
    options = {"": ctx.t("cliDefault") + (" · " + default if default else "")}
    for m in info.get("models") or []:
        if m.get("id"):
            options[m["id"]] = m.get("name") or m["id"]
    if current and current not in options:
        options[current] = current
    return list(options.items())


def model_patch(info: dict, cfg: dict, model: str) -> dict:
    target = next((m for m in info.get("models") or [] if m.get("id") == (model or info.get("default_model"))), None)
    if target and target.get("efforts") and cfg.get("effort") and cfg["effort"] not in target["efforts"]:
        return {"model": model, "effort": ""}
    return {"model": model}


MODEL_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.\-\[\]:/@]{0,79}")


def model_select(ctx: Context, parent, info: dict, cfg: dict, save) -> QComboBox:
    current = cfg.get("model") or ""
    box = combo(model_options(ctx, info, current) + [("@manual", ctx.t("manualModel"))], current)
    box.setToolTip(plain_tip(box.currentText()))

    def changed(value):
        if value != "@manual":
            save(model_patch(info, cfg, value))
            return
        box.blockSignals(True)
        box.setCurrentIndex(max(0, box.findData(current)))
        box.blockSignals(False)
        dialog = Dialog(parent, ctx.t("manualModel"), width=380)
        field = QLineEdit(current)
        field.setMaxLength(80)
        dialog.body.addWidget(field)
        dialog.buttons(ctx.t("applyModel"))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            value = field.text().strip()
            if MODEL_PATTERN.fullmatch(value):
                save(model_patch(info, cfg, value))
            else:
                ctx.toast(ctx.t("model") + ": " + value)
    box.currentIndexChanged.connect(lambda _: changed(box.currentData()))
    return box


# --- sign-in ----------------------------------------------------------------------------------------------------

def auth_block(ctx: Context, parent, ident: str) -> QWidget | None:
    poll = ctx.last_poll or {}
    auth = (poll.get("auth") or {}).get(ident)
    login = (poll.get("logins") or {}).get(ident)
    if login and login.get("running"):
        code = QLineEdit()
        code.setPlaceholderText(ctx.t("loginCode"))

        def send():
            if code.text().strip():
                ctx.call("/api/auth/input", {"agent": ident, "text": code.text()}, lambda r: code.clear())
        code.returnPressed.connect(send)
        parts = [label(ctx.t("loginWait"))]
        if login.get("url"):
            url = login["url"]
            parts.append(button(ctx.t("loginOpen"), lambda: open_external(ctx, parent, url, ask=False, schemes=("https",)),
                                primary=True))
        parts.append(row(code, button(ctx.t("loginSend"), send), stretch=False))
        parts.append(button(ctx.t("cancel"), lambda: ctx.call("/api/auth/cancel", {"agent": ident},
                                                              lambda r: refresh_all(ctx))))
        return column(*parts, spacing=4)
    if not auth:
        return None
    if auth.get("ok"):
        bits = [ctx.t("signedIn"), ctx.t("plan", p=auth["plan"]) if auth.get("plan") else auth.get("method")]
        return label(" · ".join(b for b in bits if b), muted=True)
    parts = [label(ctx.t("signedOut") if auth.get("ok") is False else ctx.t("authUnknown"))]
    if login and not login.get("running") and login.get("code"):
        tail = (login.get("output") or [""])[-1]
        failed = label(ctx.t("loginFailed") + (" " + tail if tail else ""))
        failed.setStyleSheet("color: #c62828")
        parts.append(failed)
    parts.append(row(button(ctx.t("signIn"), lambda: ctx.call("/api/auth/login", {"agent": ident},
                                                              lambda r: refresh_all(ctx)), primary=True),
                     button(ctx.t("checkAuth"), lambda: ctx.call("/api/auth/check", {"agent": ident},
                                                                 lambda r: refresh_all(ctx)))))
    return column(*parts, spacing=4)


# --- cards ------------------------------------------------------------------------------------------------------

def test_agent(ctx: Context, ident: str, btn) -> None:
    btn.setEnabled(False)
    btn.setText(ctx.t("testing"))

    def done(result):
        btn.setEnabled(True)
        btn.setText(ctx.t("test"))
        ctx.toast(ctx.t("testOk", who=who(ctx, ident), s=result.get("seconds")) if result.get("ok") else
                  ctx.t("testBad", who=who(ctx, ident), e=result.get("error") or result.get("reply") or "?"), 9000)
        ctx.refresh_meta()

    def fail(error):
        btn.setEnabled(True)
        btn.setText(ctx.t("test"))
        ctx.error(error)
    ctx.call("/api/agents/test", {"agent": ident, "lang": ctx.text.lang}, done, fail, owner=btn)


def remove_cli(ctx: Context, parent, ident: str) -> None:
    if confirm(parent, ctx.t("removeCliConfirm", n=who(ctx, ident)), ok=ctx.t("removeCli"), danger=True):
        ctx.call("/api/agents/custom", {"op": "remove", "id": base_of(ident)}, lambda r: refresh_all(ctx))


def card_head(ctx: Context, seat: str, state: str = "") -> QWidget:
    info = info_of(ctx, seat)
    swatch = label("●", wrap=False)
    swatch.setStyleSheet(f"color: {tone(ctx, seat)}")
    parts = [swatch, label(who(ctx, seat), wrap=False, bold=True)]
    if info.get("version"):
        version = label("v" + str(info["version"]), wrap=False, muted=True)
        version.setToolTip(plain_tip(str(info.get("exe") or "")))
        parts.append(version)
    if info.get("custom"):
        parts.append(label(ctx.t("custom") if info.get("verified") else ctx.t("unverified"), wrap=False, muted=True))
    if state:
        parts.append("stretch")
        parts.append(label(state, wrap=False, bold=True))
    return row(*parts)


class ParticipantsPanel(Scroll):
    """Participant cards for one chat (`chat_key`) or, without a chat, the defaults for new chats and the full
    setup (`full=True` adds tests, custom CLIs and removal, as on the settings page)."""

    def __init__(self, ctx: Context, chat_key: str | None = None, parent=None, *, full: bool = False):
        super().__init__(parent)
        self.ctx, self.chat_key, self.full = ctx, chat_key, full
        self.view: dict | None = None
        self.signature = None
        # Bound methods: Qt drops these connections when the panel is destroyed.
        ctx.meta_changed.connect(self._changed)
        ctx.poll.connect(self._changed)
        self.render()

    def _changed(self, _data: dict) -> None:
        self.render()

    @property
    def project(self) -> str | None:
        return self.chat_key.split("/", 1)[0] if self.chat_key else None

    def update_chat(self, view: dict | None) -> None:
        self.view = view
        self.render()

    def render(self, force: bool = False) -> None:
        ctx = self.ctx
        if not ctx.meta:
            return
        c = self.view if self.chat_key else None
        poll = ctx.last_poll or {}
        signature = json.dumps([c and [c.get(k) for k in ("members", "agents", "usage", "busy", "status", "next",
                                                          "mode", "roles", "summary_pending", "api_pending")],
                                poll.get("quotas"), poll.get("auth"), poll.get("logins"), poll.get("scanning"),
                                ctx.meta.get("agents"), ctx.meta.get("defaults"), ctx.meta.get("api_access"),
                                int(time.time() // 60)], sort_keys=True, default=str)
        if not force and signature == self.signature:
            return
        if not force and has_focus_inside(self):
            QTimer.singleShot(1500, self.render)  # never pull a field away while the owner edits it
            return
        self.signature = signature
        self.clear()
        if self.chat_key and c is None:
            return
        head = row(heading(ctx.t("participants"), 3), "stretch", tool("refresh", ctx.t("rescan"), self.rescan))
        self.add(head)
        self.add(label(ctx.t("forChat") if c else ctx.t("forNew"), muted=True))
        if c and c.get("api_pending"):
            self.add(card(label(ctx.t("apiResume")),
                          button(ctx.t("apiAllow"), lambda: allow_api(ctx, self, self.chat_key, c, lambda ok: None),
                                 primary=True)))
        if c:
            ids = list(c.get("members") or [])
        else:
            order = list(ctx.meta.get("order") or [])
            ids = [i for i in order if info_of(ctx, i).get("api")] + [i for i in order if not info_of(ctx, i).get("api")]
        for seat in ids:
            cfg = ((c.get("agents") or {}).get(seat) if c else
                   ((ctx.meta.get("defaults") or {}).get("agents") or {}).get(seat)) or {}
            widget = self.card(seat, cfg, (c.get("usage") or {}).get(seat) if c else None, c)
            if not c and not self.full:
                info = info_of(ctx, seat)
                status = info.get("model") if info.get("api") else "CLI" if info.get("found") else ctx.t("unavailable")
                widget = Fold(f"{who(ctx, seat)} · {status}", widget,
                              open=bool(info.get("api") or ((poll.get("logins") or {}).get(seat) or {}).get("running")))
            self.add(widget)
        if not c and self.full:
            self.add(Fold(ctx.t("customCli"), custom_form(ctx, self)))
        self.finish()

    def rescan(self) -> None:
        self.ctx.call("/api/rescan", {}, lambda r: refresh_all(self.ctx))

    def save(self, seat: str, patch: dict) -> None:
        ctx = self.ctx
        if self.chat_key:
            ctx.call("/api/chat/settings", {"chat": self.chat_key, "agents": {seat: patch}},
                     lambda r: ctx.backend.room.touch(), lambda e: (ctx.error(e), self.render(True)))
        else:
            ctx.call("/api/defaults", {"agents": {seat: patch}}, lambda r: ctx.refresh_meta(),
                     lambda e: (ctx.error(e), self.render(True)))

    def ask(self, seat: str) -> None:
        def go(ok):
            if ok:
                self.ctx.call("/api/chat/ask", {"chat": self.chat_key, "agent": seat}, lambda r: None)
        allow_api(self.ctx, self, self.chat_key, self.view or {}, go)

    def summarize(self, seat: str) -> None:
        def go(ok):
            if ok:
                self.ctx.call("/api/chat/summary", {"chat": self.chat_key, "agent": seat}, lambda r: None)
        allow_api(self.ctx, self, self.chat_key, self.view or {}, go)

    def card(self, seat: str, cfg: dict, usage: dict | None, c: dict | None) -> QWidget:
        ctx = self.ctx
        base = base_of(seat)
        info = info_of(ctx, seat)
        state = ""
        if c:
            if seat in (c.get("busy") or []):
                state = ctx.t("answering")
            elif seat in (c.get("queue") or []):
                state = ctx.t("queued")
            elif c.get("status") != "idle" and c.get("mode") == "discuss" and c.get("next") == seat:
                state = ctx.t("next")
        head = card_head(ctx, seat, state)
        accent = tone(ctx, seat)
        if info.get("api"):
            return api_card(ctx, self, seat, info, head, usage, c, self.project)
        if re.fullmatch(r"api-[0-9a-f]{18}", base):
            return card(head, label(ctx.t("apiGone"), muted=True), accent=accent)
        if (ctx.last_poll or {}).get("scanning", ctx.meta.get("scanning")) and not info.get("found"):
            return card(head, label(ctx.t("scanning"), muted=True), accent=accent)
        if info.get("needs_stdin"):
            def use_stdin():
                if confirm(self, ctx.t("stdinConfirm")):
                    ctx.call("/api/agents/custom", {"op": "stdin", "id": base}, lambda r: refresh_all(ctx))
            return card(head, label(ctx.t("legacyPrompt"), muted=True),
                        row(button(ctx.t("useStdin"), use_stdin),
                            button(ctx.t("removeCli"), lambda: remove_cli(ctx, self, seat), danger=True)
                            if not c else None), accent=accent)
        if not info.get("found"):
            return card(head, label(ctx.t("notFound")),
                        row(button(ctx.t("rescan"), self.rescan, icon_name="refresh"),
                            button(ctx.t("cliPath"), lambda: edit_cli_path(ctx, self, base), icon_name="folder")
                            if can_choose_cli(ctx, base) else None,
                            button(ctx.t("removeCli"), lambda: remove_cli(ctx, self, seat), danger=True)
                            if info.get("custom") and not c else None), accent=accent)
        parts: list = [head]
        role = c and (c.get("roles") or {}).get(seat)
        if role:
            parts.append(label(f"{ctx.t('role')}: {ctx.t('role_' + role) if ctx.text.has('ui', 'role_' + role) else role}",
                               muted=True))
        parts.append(auth_block(ctx, self, base))
        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        save = lambda patch: self.save(seat, patch)  # noqa: E731
        models = info.get("models") or []
        known = next((m for m in models if m.get("id") == (cfg.get("model") or info.get("default_model"))), None)
        if info.get("has_model") is not False:
            form.addRow(ctx.t("model"), model_select(ctx, self, info, cfg, save))
        if info.get("has_effort") is not False:
            efforts = (known or {}).get("efforts") or info.get("efforts") or []
            options = list(dict.fromkeys([*efforts, cfg.get("effort")]))
            options = [e for e in options if e]
            default = ctx.t("cliDefault") + (": " + info["default_effort"] if info.get("default_effort") else "")
            if options:
                effort = combo([("", default)] + [(e, e) for e in options], cfg.get("effort") or "",
                               lambda v: save({"effort": v}))
            else:
                effort = QLineEdit(cfg.get("effort") or "")
                effort.setPlaceholderText(ctx.t("cliDefault"))
                effort.editingFinished.connect(lambda: save({"effort": effort.text().strip()}))
            form.addRow(ctx.t("effort"), effort)
        form_box = QWidget()
        form_box.setLayout(form)
        parts.append(form_box)
        if c:
            used = (usage or {}).get("used")
            window = (usage or {}).get("window") or (known or {}).get("context")
            if used is not None or base in BUILTIN:
                percent = used / window * 100 if used is not None and window else None
                note = usage.get("model") if usage and usage.get("model") and usage.get("model") != cfg.get("model") else ""
                parts.append(Meter(ctx.t("context"), f"{tokens(used)} / {tokens(window)}" if used is not None else
                                   ctx.t("noData"), percent, note))
        quota = ((ctx.last_poll or {}).get("quotas") or {}).get(base)
        if quota and quota.get("windows"):
            for w in quota["windows"]:
                parts.append(Meter(window_label(ctx, w), f"{round(w.get('used') or 0)}%", w.get("used") or 0,
                                   reset_text(ctx, w.get("resets_at"))))
        elif base in BUILTIN:
            parts.append(label(ctx.t("limitUnknown"), muted=True))
        actions = []
        if c:
            ask = button(ctx.t("askNow"), lambda: self.ask(seat), icon_name="bolt")
            ask.setEnabled(seat not in (c.get("busy") or []))
            summary = button(ctx.t("summary"), lambda: self.summarize(seat), icon_name="doc",
                             tip=ctx.t("summaryBy", who=who(ctx, seat)))
            summary.setEnabled(not c.get("summary_pending"))
            actions += [ask, summary]
        # Rare settings: daily limit, CLI path, test and removal.
        more = []
        limit = QSpinBox()
        limit.setRange(0, 10000)
        limit.setSpecialValueText("∞")
        limit.setValue(int(info.get("limit") or 0))
        limit.editingFinished.connect(lambda: ctx.call("/api/agents/limit", {"agent": base, "limit": limit.value()},
                                                       lambda r: ctx.refresh_meta()))
        more.append(row(label(ctx.t("dailyLimit"), wrap=False), limit,
                        label(ctx.t("calls", n=info.get("calls_today") or 0), wrap=False, muted=True)))
        extra = []
        if not c:
            test = button(ctx.t("test"))
            test.clicked.connect(lambda: test_agent(ctx, seat, test))
            extra.append(test)
            if info.get("custom"):
                extra.append(button(ctx.t("removeCli"), lambda: remove_cli(ctx, self, seat), danger=True))
        if can_choose_cli(ctx, base):
            extra.append(button(ctx.t("cliPath"), lambda: edit_cli_path(ctx, self, base), icon_name="folder"))
        if info.get("release"):
            extra.append(button(release_summary(ctx, info["release"]), lambda: open_updates(ctx, self)))
        if extra:
            more.append(row(*extra))
        if actions:
            parts.append(row(*actions))
        parts.append(Fold(ctx.dt("set.more"), column(*more, spacing=4), open=self.full))
        return card(*parts, accent=accent)


# --- API profiles -------------------------------------------------------------------------------------------------

def change_profile(ctx: Context, body: dict, done=None, fail=None) -> None:
    def ok(result):
        ctx.refresh_meta()
        ctx.backend.room.touch()
        if result.get("warnings"):
            ctx.toast(ctx.t(result["warnings"][0]), 15000)
            if done:
                done(False)
            return
        if done:
            done(True)
    ctx.call("/api/agents/api", body, ok, fail or (lambda e: ctx.toast(profile_error(ctx, e), 9000)))


def edit_profile(ctx: Context, parent, profile: dict | None = None) -> None:
    """Add or edit an API profile. The key lives only in the password field until it is submitted."""
    options = ctx.meta.get("providers") or {}
    dialog = Dialog(parent, ctx.t("apiEdit" if profile else "apiAdd"), width=560)
    form = dialog.form()
    provider = combo([(k, v.get("name")) for k, v in options.items()], (profile or {}).get("provider"))
    provider.setEnabled(not profile)
    name = QLineEdit((profile or {}).get("name") or "")
    name.setMaxLength(40)
    model = QLineEdit((profile or {}).get("model") or "")
    model.setMaxLength(150)
    model.setEnabled(not profile)
    resource = QLineEdit((profile or {}).get("resource") or "")
    resource.setMaxLength(63)
    resource.setEnabled(not profile)
    key = QLineEdit()
    key.setEchoMode(QLineEdit.EchoMode.Password)
    key.setMaxLength(8192)
    if profile and profile.get("found"):
        key.setPlaceholderText(ctx.t("apiKeep"))
    remember = QCheckBox(ctx.t("apiRemember"))
    remember.setChecked(bool((profile or {}).get("remembered")))
    hint = label("", muted=True)
    endpoint = label("", muted=True, selectable=True)
    form.addRow(ctx.t("apiProvider"), provider)
    resource_label = label("")
    form.addRow(resource_label, resource)
    form.addRow(ctx.t("model"), model)
    form.addRow("", endpoint)
    key_label = label(ctx.t("apiKey"))
    form.addRow(key_label, key)
    form.addRow("", remember)
    form.addRow("", hint)

    def number(value, low, high):
        box = QSpinBox()
        box.setRange(low, high)
        box.setValue(int(value))
        return box

    def price(value):
        box = QDoubleSpinBox()
        box.setRange(0, 999999)
        box.setDecimals(6)
        box.setSpecialValueText("—")
        box.setValue(float(value or 0))
        return box
    daily = number((profile or {}).get("daily", 20), 1, 10000)
    maximum = number((profile or {}).get("max_output", 2048), 64, 65536)
    incoming, outgoing, cap = (price((profile or {}).get(k)) for k in ("input_price", "output_price", "cap"))
    limits = label("", muted=True)
    extra = QWidget()
    extra_form = QFormLayout(extra)
    extra_form.addRow(ctx.t("cliName"), name)
    extra_form.addRow(ctx.t("apiDaily"), daily)
    extra_form.addRow(ctx.t("apiMax"), maximum)
    prices = [(ctx.t("apiIn"), incoming), (ctx.t("apiOut"), outgoing), (ctx.t("apiCap"), cap)]
    for text, box in prices:
        extra_form.addRow(text, box)
    estimate = label(ctx.t("apiEstimate"), muted=True)
    extra_form.addRow("", estimate)
    dialog.body.addWidget(limits)
    advanced = Fold(ctx.t("apiExtra"), extra)
    dialog.body.addWidget(advanced)
    error = label("")
    error.setStyleSheet("color: #c62828")
    dialog.body.addWidget(error)
    store = {"dpapi": "Windows DPAPI", "keychain": "Keychain", "secret-service": "Secret Service"}.get(
        ctx.meta.get("key_store"))

    def explain():
        entry = options.get(provider.currentData()) or {}
        hint.setText(ctx.t("apiDemo" if ctx.meta.get("demo") else "apiLocal" if entry.get("local") else
                           "apiNoStore" if not store else "apiProtected" if remember.isChecked() else "apiMemory",
                           store=store or ""))

    def address():
        entry = options.get(provider.currentData()) or {}
        endpoint.setText(str(entry.get("url") or "").replace("{resource}", resource.text().strip() or "{…}")
                         .replace("{model}", model.text().strip() or "{…}"))

    def select():
        entry = options.get(provider.currentData()) or {}
        key.clear()  # switching provider or region never carries a key to another host
        if not profile:
            for field in (resource, model, name):
                field.clear()
        name.setPlaceholderText(str(entry.get("name") or "").split(" · ")[0])
        has_resource = bool(entry.get("resource"))
        resource_label.setVisible(has_resource)
        resource.setVisible(has_resource)
        if has_resource:
            resource_label.setText(ctx.t("apiResource_" + entry["resource"]))
        resource.setPlaceholderText("us-east-1" if entry.get("resource") == "region" else "")
        model.setPlaceholderText({"azure": ctx.t("apiDeployment"), "yandex": "gpt://…/…",
                                  "openrouter": "provider/model", "perplexity": "provider/model",
                                  "cloudflare": "@cf/…", "fireworks": "accounts/…/models/…"}.get(
            provider.currentData(), ctx.t("apiModelHint")))
        no_key = bool(entry.get("local") or ctx.meta.get("demo"))
        key.setVisible(not no_key)
        key_label.setVisible(not no_key)
        key_label.setText(ctx.t("apiAccessToken" if provider.currentData() == "gigachat" else "apiKey"))
        remember.setVisible(not no_key and bool(store or (profile or {}).get("remembered")))
        remember.setChecked(not no_key and bool((profile or {}).get("remembered")))
        for text, box in prices:
            box.setVisible(not entry.get("local"))
        estimate.setVisible(not entry.get("local"))
        error.clear()
        explain()
        address()

    def refresh_limits():
        limits.setText(ctx.t("apiDefaults", daily=daily.value(), max=maximum.value()))
    provider.currentIndexChanged.connect(lambda _: select())
    resource.textEdited.connect(lambda _: (key.clear(), address()))
    model.textEdited.connect(lambda _: address())
    remember.toggled.connect(lambda _: explain())
    daily.valueChanged.connect(lambda _: refresh_limits())
    maximum.valueChanged.connect(lambda _: refresh_limits())
    select()
    refresh_limits()
    dialog.buttons(ctx.t("apiSave"))
    dialog.box.accepted.disconnect()
    dialog.box.addButton(guide_button(ctx, "providers"), QDialogButtonBox.ButtonRole.HelpRole)

    def save():
        entry = options.get(provider.currentData()) or {}
        secret = key.text()
        needs_key = key.isVisible() and not (profile or {}).get("found")
        if entry.get("resource") and not resource.text().strip():
            error.setText(ctx.t("apiResource_" + entry["resource"]))
            return
        if not model.text().strip():
            error.setText(ctx.t("apiModelHint"))
            return
        if key.isVisible() and ((secret and not re.fullmatch(r"[!-~]{8,8192}", secret)) or (needs_key and not secret)):
            error.setText(ctx.t("apiBadKey"))
            return
        if (cap.value() or incoming.value() or outgoing.value()) and not (incoming.value() and outgoing.value()):
            advanced.set_open(True)
            error.setText(ctx.t("apiRatesNeeded"))
            return
        if (profile or {}).get("remembered") and not remember.isChecked() and not confirm(dialog, ctx.t("apiUnsaved")):
            return
        dialog.ok_button.setEnabled(False)

        def done(ok):
            key.clear()
            dialog.ok_button.setEnabled(True)
            if ok:
                ctx.toast(ctx.t("apiSaved"))
                dialog.accept()

        def fail(e):
            dialog.ok_button.setEnabled(True)
            error.setText(ctx.t("apiSaveFailed") + " " + profile_error(ctx, e))
        change_profile(ctx, {"op": "edit" if profile else "add", "id": (profile or {}).get("id"),
                             "name": name.text().strip(), "provider": provider.currentData(),
                             "resource": resource.text().strip(), "model": model.text().strip(),
                             "key": secret.strip() if key.isVisible() else "",
                             "remember": key.isVisible() and remember.isChecked(), "daily": daily.value(),
                             "max_output": maximum.value(), "input_price": f"{incoming.value():.6f}",
                             "output_price": f"{outgoing.value():.6f}", "cap": f"{cap.value():.6f}"}, done, fail)
    dialog.box.accepted.connect(save)
    dialog.finished.connect(lambda _: key.clear())
    dialog.exec()


def api_card(ctx: Context, parent, seat: str, profile: dict, head, usage, chat_view, project) -> QWidget:
    def change(op):
        if op == "remove" and not confirm(parent, ctx.t("apiRemove", name=api_label(ctx, profile)), danger=True):
            return
        if op == "lock" and profile.get("remembered") and not confirm(parent, ctx.t("apiForget")):
            return
        change_profile(ctx, {"op": op, "id": profile["id"]})
    buttons = []
    if profile.get("found"):
        buttons.append(tool("edit", ctx.t("apiEdit"), lambda: edit_profile(ctx, parent, profile)))
    else:
        buttons.append(button(ctx.t("apiUnlock"), lambda: edit_profile(ctx, parent, profile), primary=True))
    if not chat_view:
        if profile.get("found"):
            test = button(ctx.t("test"))

            def run_test():
                if profile.get("local") or ctx.meta.get("demo") or confirm(parent, ctx.t("apiTest",
                                                                                         name=api_label(ctx, profile))):
                    test_agent(ctx, profile["id"], test)
            test.clicked.connect(run_test)
            buttons.append(test)
        buttons.append(button(ctx.t("removeCli"), lambda: change("remove"), danger=True))
    elif profile.get("found"):
        buttons.append(button(ctx.t("askNow"), lambda: parent.ask(seat)))
        buttons.append(button(ctx.t("summary"), lambda: parent.summarize(seat)))
    if (profile.get("found") or profile.get("remembered")) and project:
        buttons.append(button(ctx.t("access"), lambda: edit_access(ctx, parent, profile, project)))
    if (profile.get("found") or profile.get("remembered")) and not profile.get("local") and not ctx.meta.get("demo"):
        buttons.append(button(ctx.t("apiLock"), lambda: change("lock")))
    parts = [head, label(api_label(ctx, profile), muted=True)]
    if not profile.get("found"):
        parts.append(label(ctx.t("apiRestoreFailed" if profile.get("remembered") else "apiNeedKey")))
    elif profile.get("remembered"):
        parts.append(label(ctx.t("apiStored"), muted=True))
    if project:
        rule = api_rule(ctx, project, profile["id"])
        parts.append(label(ctx.t("level_" + rule["level"]) + " · " + api_scope(ctx, rule)))
    parts.append(label(ctx.t("apiToday", n=profile.get("calls_today", 0), max=profile.get("daily", 0))))
    if not profile.get("local") and not ctx.meta.get("demo"):
        def usd(n):
            return "$" + (f"{float(n):.2f}" if float(n or 0) >= 0.01 or not n else f"{float(n):.6f}".rstrip("0"))
        parts.append(label(ctx.t("apiCost", sum=usd(profile.get("cost_today") or 0) +
                                 (" / " + usd(profile["cap"]) if float(profile.get("cap") or 0) else ""))
                           if float(profile.get("input_price") or 0) else ctx.t("apiNoPrice"), muted=True))
    if usage and usage.get("used") is not None:
        parts.append(label(ctx.t("apiTokens", n=("≈ " if usage.get("estimated") else "") + str(usage["used"]))))
    parts.append(row(*buttons))
    return card(*parts, accent=tone(ctx, seat))


def edit_access(ctx: Context, parent, profile: dict, project: str) -> None:
    """What an API profile may read in one project: when it asks, and whether files and Git are included."""
    projects = {p["id"]: p for p in ctx.backend.call("/api/tree").get("projects", [])}
    folder = projects.get(project)
    if not folder:
        return
    rule = api_rule(ctx, project, profile["id"])
    dialog = Dialog(parent, ctx.t("access"), width=520)
    dialog.body.addWidget(label(api_label(ctx, profile), bold=True))
    dialog.body.addWidget(label(str(folder.get("path") or ""), muted=True, selectable=True))
    dialog.body.addWidget(label(ctx.t("accessWhen"), bold=True))
    group = QButtonGroup(dialog)
    for level in ("ask", "chat", "free"):
        radio = QRadioButton(ctx.t("level_" + level))
        radio.setChecked(rule["level"] == level)
        radio.setProperty("level", level)
        group.addButton(radio)
        dialog.body.addWidget(radio)
        dialog.body.addWidget(label(ctx.t("explain_" + level), muted=True))
    dialog.body.addWidget(label(ctx.t("accessExtra"), bold=True))
    files = checkbox(ctx.t("accessFiles"), bool(rule.get("attachments")))
    git = checkbox(ctx.t("accessGit"), bool(rule.get("git")))
    dialog.body.addWidget(files)
    dialog.body.addWidget(git)
    dialog.body.addWidget(label(ctx.t("accessCaution"), muted=True))
    error = label("")
    dialog.body.addWidget(error)
    dialog.buttons(ctx.t("accessSave"))
    dialog.box.accepted.disconnect()
    dialog.box.addButton(guide_button(ctx, "sharing"), QDialogButtonBox.ButtonRole.HelpRole)

    def save():
        level = group.checkedButton().property("level")
        if (level, files.isChecked(), git.isChecked()) == (rule["level"], rule.get("attachments"), rule.get("git")):
            dialog.accept()
            return

        def done(_):
            ctx.refresh_meta()
            ctx.toast(ctx.t("accessSaved"))
            dialog.accept()
        ctx.call("/api/agents/access", {"project": project, "id": profile["id"], "level": level,
                                        "attachments": files.isChecked(), "git": git.isChecked(),
                                        "revision": rule.get("revision")}, done,
                 lambda e: error.setText(profile_error(ctx, e)), owner=dialog)
    dialog.box.accepted.connect(save)
    dialog.exec()


def allow_api(ctx: Context, parent, chat_key: str, view: dict, done) -> None:
    """Consent before API participants read a saved chat again; `done(True)` once allowed or not needed."""
    ids = list((view or {}).get("api_pending") or [])
    if not ids:
        done(True)
        return
    if any(not found(ctx, i) for i in ids):
        ctx.toast(ctx.t("apiNeedKey"))
        done(False)
        return
    project = chat_key.split("/", 1)[0]
    if not confirm(parent, api_notice(ctx, project, ids) + "\n\n" + ctx.t("apiConfirm")):
        done(False)
        return
    ctx.call("/api/chat/allow-api", {"chat": chat_key, "ids": ids, "consent": api_consent(ctx, project, ids)},
             lambda r: (ctx.backend.room.touch(), done(True)), lambda e: (ctx.error(e), done(False)))


class ApiRequests(QWidget):
    """API participants waiting for the owner to review exactly what they would send."""

    def __init__(self, ctx: Context, chat_key: str, parent=None):
        super().__init__(parent)
        self.ctx, self.chat_key = ctx, chat_key
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.items: list = []
        self.hide()

    def update_chat(self, view: dict | None) -> None:
        items = list((view or {}).get("api_requests") or [])
        if items == self.items:
            return
        self.items = items
        while self.box.count():
            widget = self.box.takeAt(0).widget()
            if widget:
                widget.deleteLater()
        for item in items:
            self.box.addWidget(card(row(label(self.ctx.t("apiWaiting", name=who(self.ctx, item.get("who"))), bold=True),
                                        "stretch", button(self.ctx.t("apiPreview"), lambda i=item: self.review(i),
                                                          primary=True))))
        self.setVisible(bool(items))

    def review(self, item: dict) -> None:
        ctx = self.ctx
        chat = self.chat_key

        def run(action, done):
            ctx.call("/api/chat/review-api", {"chat": chat, "token": item.get("token"), "action": action}, done,
                     lambda e: ctx.toast(profile_error(ctx, e), 9000))

        def show(preview):
            if item.get("who") != preview.get("who"):
                return
            dialog = Dialog(self, ctx.t("apiPreview"), width=640)
            dialog.body.addWidget(label(api_label(ctx, info_of(ctx, item.get("who"))), bold=True))
            dialog.body.addWidget(label(ctx.t("apiReviewInfo"), muted=True))
            text = QPlainTextEdit(visible_controls(str(preview.get("prompt") or "")))
            text.setReadOnly(True)
            text.setFont(mono_font())
            text.setMinimumHeight(320)
            dialog.body.addWidget(text, 1)
            deny = dialog.box.addButton(ctx.t("apiDeny"), dialog.box.ButtonRole.DestructiveRole)
            dialog.buttons(ctx.t("apiOnce"))
            deny.clicked.connect(lambda: (run("deny", lambda r: ctx.backend.room.touch()), dialog.reject()))
            dialog.box.accepted.disconnect()
            dialog.box.accepted.connect(lambda: (run("approve", lambda r: ctx.backend.room.touch()), dialog.accept()))
            dialog.exec()
        run("preview", show)


CONTROLS = re.compile("[\u0000-\u0008\u000b-\u001f\u007f-\u009f­؜​-‏ -‮⁠-⁯"
                      "⟦﻿]")


def visible_controls(text: str) -> str:
    """Formatting and control characters shown as ⟦U+xxxx⟧, as the page does before a review."""
    return CONTROLS.sub(lambda m: "⟦U+%04x⟧" % ord(m.group(0)), text)


# --- custom CLIs --------------------------------------------------------------------------------------------------

def custom_form(ctx: Context, parent) -> QWidget:
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(label(ctx.t("customLead"), muted=True))
    form = QFormLayout()
    name = QLineEdit()
    name.setPlaceholderText("Gemini")
    command = QLineEdit()
    command.setPlaceholderText("gemini --output-format json")
    output = QLineEdit("text")
    output.setToolTip(f"{ctx.t('outText')}: text · {ctx.t('outJson')}: json:response")
    flag = QLineEdit()
    flag.setPlaceholderText("-m")
    resume = QLineEdit()
    resume.setPlaceholderText("--resume {session}")
    resume.setToolTip(ctx.t("cliSessionHelp"))
    field = QLineEdit()
    field.setPlaceholderText("session_id")
    field.setToolTip(ctx.t("cliSessionHelp"))

    def browse():
        path = pick_file(parent, ctx.t("cliPath"))
        if path:
            command.setText(with_program(command.text(), path))
    form.addRow(ctx.t("cliName"), name)
    form.addRow(ctx.t("cliCommand"), row(command, tool("folder", ctx.t("cliPath"), browse), stretch=False))
    form.addRow("", label(ctx.t("privatePrompt"), muted=True))
    form.addRow(ctx.t("cliOutput"), output)
    form.addRow(ctx.t("cliModelFlag"), flag)
    form.addRow(ctx.t("cliResume"), resume)
    form.addRow(ctx.t("cliSession"), field)
    layout.addLayout(form)

    def preset():
        g = ctx.meta.get("gemini") or {}
        name.setText(g.get("name", ""))
        command.setText(g.get("command", ""))
        output.setText(g.get("output", ""))
        flag.setText(g.get("model_flag", ""))
        resume.setText(g.get("resume") or "")
        field.setText(g.get("session_field") or "")

    def add():
        ctx.call("/api/agents/custom", {"name": name.text(), "command": command.text(),
                                        "output": output.text().strip() or "text", "model_flag": flag.text(),
                                        "prompt": "stdin", "resume": resume.text(), "session_field": field.text()},
                 lambda r: refresh_all(ctx))
    layout.addWidget(row(button(ctx.t("addCli"), add, icon_name="plus", primary=True),
                         button(ctx.t("geminiPreset"), preset)))
    return box


# --- CLI release information ---------------------------------------------------------------------------------------

def release_summary(ctx: Context, item: dict | None) -> str:
    if not item:
        return ""
    # Before the first check the status is only "unknown": name the action instead of a bare word, as the page does.
    status = (ctx.tt("changed") if item.get("changed") else ctx.tt("busy") if item.get("busy") else
              ctx.tt("updates") if item.get("status") == "unknown" and not item.get("latest") else
              ctx.tt(item.get("status", "")))
    return " · ".join(x for x in (status, item.get("latest") and not item.get("changed") and "v" + item["latest"],
                                  item.get("stale") and ctx.tt("stale")) if x)


class UpdatesView(Scroll):
    """Published CLI versions. Off by default; checks only on request (or automatically when the owner allows);
    never installs anything."""

    def __init__(self, ctx: Context, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self.refresh())
        self.refresh()

    def refresh(self, path: str = "updates", body: dict | None = None) -> None:
        self.timer.stop()
        self.ctx.call("/api/cli/" + path, body or {}, self.render,
                      lambda e: (self.clear(), self.add(label(self.ctx.tt("teamError"))),
                                 self.add(button(self.ctx.tt("refresh"), self.refresh))),
                      owner=self, slot="cli-updates", method="GET" if path == "updates" else "POST")

    def render(self, info: dict) -> None:
        ctx = self.ctx
        self.clear()
        now = time.time()
        self.add(label(ctx.tt("updateDemo") if info.get("demo") else ctx.tt("updateHint"), muted=True))
        auto = checkbox(ctx.tt("automatic"), bool(info.get("automatic")),
                        lambda on: self.refresh("preferences", {"automatic": on}))
        check_all = button(ctx.tt("checkAll"), lambda: self.refresh("check", {"id": ""}), icon_name="refresh",
                           primary=True)
        check_all.setEnabled(any(r.get("channels") and not r.get("changed") and not r.get("busy") and
                                 (r.get("retry") or 0) <= now for r in info.get("rows") or []))
        self.add(row(auto, check_all))
        for item in info.get("rows") or []:
            parts = []
            title = "Codex Desktop" if item.get("distribution") == "desktop" else \
                item.get("distribution") or ctx.tt("unknownSource")
            parts.append(row(label(who(ctx, item.get("agent")), wrap=False, bold=True), label(title, wrap=False),
                             label(ctx.tt("selected"), wrap=False, muted=True) if item.get("selected") else None))
            if item.get("exe"):
                parts.append(label(item["exe"], muted=True, selectable=True))
            parts.append(label(release_summary(ctx, item), bold=True))
            form = QFormLayout()
            form.addRow(ctx.tt("installed"), label(item.get("installed") or "—"))
            if item.get("local"):
                form.addRow(ctx.tt("newer"), label(item["local"]))
            if item.get("channels"):
                form.addRow(ctx.tt("published"), label(item.get("latest") or "—"))
            locale = QLocale(ctx.text.lang.replace("-", "_"))
            if (item.get("checked") or 0) > 0:
                form.addRow(ctx.tt("checked"), label(locale.toString(QDateTime.fromSecsSinceEpoch(int(item["checked"])))))
            retry = (item.get("retry") or 0) > now
            if retry:
                form.addRow(ctx.tt("retryAt"), label(locale.toString(QDateTime.fromSecsSinceEpoch(int(item["retry"])))))
            holder = QWidget()
            holder.setLayout(form)
            parts.append(holder)
            if item.get("source"):
                parts.append(label(item["source"], muted=True, selectable=True))
            controls = []
            if item.get("channels"):
                channel = combo([(k, ctx.tt("previewChannel" if k == "preview" else k)) for k in item["channels"]],
                                item.get("channel"),
                                lambda v, d=item.get("distribution"): self.refresh("preferences",
                                                                                    {"product": d, "channel": v}))
                check = button(ctx.tt("check"), lambda i=item.get("id"): self.refresh("check", {"id": i}))
                check.setEnabled(not item.get("busy") and not retry and not item.get("changed"))
                controls += [channel, check]
            if item.get("notes"):
                url = item["notes"]
                controls.append(button(ctx.tt("notes"), lambda u=url: open_external(ctx, self, u, schemes=("https",))))
            if controls:
                parts.append(row(*controls))
            self.add(card(*parts))
        self.finish()
        if any(r.get("busy") for r in info.get("rows") or []):
            self.timer.start(600)
        elif any((r.get("retry") or 0) > now for r in info.get("rows") or []):
            self.timer.start(10000)


def open_updates(ctx: Context, parent) -> None:
    dialog = Dialog(parent, ctx.tt("updates"), width=620)
    dialog.resize(680, 620)
    dialog.body.addWidget(UpdatesView(ctx, dialog), 1)
    dialog.buttons(None)
    dialog.exec()


# --- optional components ---------------------------------------------------------------------------------------------

def component_info(ctx: Context, group: str, status: dict | None) -> dict | None:
    return next((c for c in (status or {}).get("components") or [] if c.get("group") == group), None)


def install_component(ctx: Context, parent, group: str, done=None, folder: str | None = None,
                      slot: QVBoxLayout | None = None) -> None:
    """Download (or take from `folder`) a component with progress and Stop; `done(report)` after success."""
    progress = Progress(ctx, ctx.lt("install"))
    own_dialog = None
    if slot is not None:
        slot.addWidget(progress)
    else:
        own_dialog = Dialog(parent, ctx.lt(group), width=520)
        own_dialog.body.addWidget(progress)
        own_dialog.show()

    def finish(text: str | None):
        progress.deleteLater()
        if own_dialog:
            own_dialog.close()
        if text:
            ctx.toast(text, 9000)

    def started(result):
        watch = JobWatch(ctx, result["job"], ended, failed, update, owner=progress)
        progress.stopped.connect(watch.stop)

    def update(p):
        progress.set(p.get("done", 0), p.get("total", 0),
                     ctx.lt("downloadOf", file=p.get("label", ""), done=size_text(p.get("done", 0)),
                            total=size_text(p.get("total", 0))))

    def ended(report):
        if report.get("cancelled"):
            finish(ctx.lt("cancelledDl"))
            return
        finish(ctx.lt("installed") + (" · " + ctx.lt("restartNeeded") if report.get("restart") else ""))
        ctx.refresh_meta()
        if done:
            done(report)

    def failed(error):
        finish(None)
        ctx.error(error)
    body = {"op": "install", "group": group}
    if folder:
        body["folder"] = folder
    ctx.call("/api/library/component", body, started, failed)


def component_offer(ctx: Context, group: str, reason: str = "", parent=None, done=None) -> QWidget:
    """The offer shown where a feature needs a component, such as password protection for an archive."""
    holder = QWidget(parent)
    layout = QVBoxLayout(holder)
    layout.setContentsMargins(0, 0, 0, 0)
    holder.hide()

    def show(status):
        info = component_info(ctx, group, status)
        if not info or info.get("installed"):
            holder.hide()
            return
        if not info.get("supported"):
            layout.addWidget(label(ctx.lt("unsupported", p=info.get("platform") or "?"), muted=True))
        else:
            text = ctx.lt(reason, size=size_text(info.get("download_size"))) if reason else \
                ctx.lt("install") + f" ({size_text(info.get('download_size'))})"
            offer = button(text, None, primary=True)

            def go():
                offer.hide()
                install_component(ctx, holder, group, lambda r: (holder.hide(), done(r) if done else None),
                                  slot=layout)
            offer.clicked.connect(go)
            layout.addWidget(offer)
        holder.show()
    ctx.call("/api/library/status", {}, show, lambda e: None, owner=holder)
    return holder


class ComponentsView(Scroll):
    def __init__(self, ctx: Context, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.refresh()

    def refresh(self, note: dict | None = None) -> None:
        self.ctx.call("/api/library/status", {}, lambda s: self.render(s, note), owner=self, slot="components")

    def render(self, status: dict, note: dict | None = None) -> None:
        ctx = self.ctx
        self.clear()
        self.add(label(ctx.lt("compLead"), muted=True))
        for c in status.get("components") or []:
            licenses = "; ".join([f"{n} {p.get('version')} ({p.get('license')})" for n, p in (c.get("packages") or {}).items()] +
                                 ([f"{c['model']['name']} ({c['model'].get('license')})"] if (c.get("model") or {}).get("name") else []))
            slot_box = QWidget()
            slot = QVBoxLayout(slot_box)
            slot.setContentsMargins(0, 0, 0, 0)
            parts = [row(label(ctx.lt(c["group"]), wrap=False, bold=True),
                         label(ctx.lt("installed") if c.get("installed") else ctx.lt("notInstalled"), wrap=False,
                               muted=True)),
                     label(f"{ctx.lt('size')}: {size_text(c.get('download_size'))} · {ctx.lt('licenses')}: {licenses}",
                           muted=True)]
            if not c.get("supported"):
                parts.append(label(ctx.lt("unsupported", p=c.get("platform") or "?"), muted=True))
            else:
                group = c["group"]
                actions = []
                if not c.get("installed"):
                    actions.append(button(ctx.lt("install") + f" ({size_text(c.get('download_size'))})",
                                          lambda g=group, s=slot: install_component(ctx, self, g, self.refresh, slot=s),
                                          primary=True))

                    def from_folder(g=group, s=slot):
                        folder = pick_folder(self, ctx.lt("installFrom"))
                        if folder:
                            install_component(ctx, self, g, self.refresh, folder, slot=s)
                    actions.append(button(ctx.lt("installFrom"), from_folder))
                if c.get("rollback"):
                    actions.append(button(ctx.lt("rollbackComp"), lambda g=group: ctx.call(
                        "/api/library/component", {"op": "rollback", "group": g},
                        lambda r: (ctx.toast(ctx.lt("restartNeeded")), self.refresh()))))
                if c.get("installed"):
                    actions.append(button(ctx.lt("removeComp"), lambda g=group: self.remove(g)))
                parts.append(row(*actions))
            if note and note.get("group") == c["group"]:
                parts.append(label(ctx.lt("installed") + (" · " + ctx.lt("restartNeeded") if note.get("restart") else "")))
            parts.append(slot_box)
            self.add(card(*parts))
        self.finish()

    def remove(self, group: str) -> None:
        if not confirm(self, self.ctx.lt("removeComp") + " · " + self.ctx.lt(group) + "?", danger=True):
            return
        self.ctx.call("/api/library/component", {"op": "remove", "group": group},
                      lambda r: (self.ctx.toast(self.ctx.lt("restartNeeded") if r.get("restart") else self.ctx.lt("done")),
                                 self.refresh()))
