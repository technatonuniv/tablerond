"""Shared pieces of the Team pages in the desktop window — sheets (the page's modal), connection cards, exact text
and JSON views, number fields — and the read-only views: the saved report, probes, statistics, forecasts,
insights, the observer and the inbox (web/teams.js helpers and web/team-insights.js). The owner controls live in
desktop_team_controls and the records in desktop_team_records."""
from __future__ import annotations

import json

from PySide6.QtCore import QRegularExpression, Qt
from PySide6.QtGui import QRegularExpressionValidator
from PySide6.QtWidgets import QCheckBox, QGridLayout, QLineEdit, QPlainTextEdit, QPushButton, QWidget

from .desktop_chat_tools import save_bytes, usd_text
from .desktop_participants import api_scope, open_updates, release_summary, visible_controls
from .desktop_widgets import (Context, Dialog, Fold, Scroll, button, card, column, combo, label, mono_font, row,
                              start_side)


POLICY_READ = ["list_files", "read_file", "search_code", "get_diff"]
POLICY_JOBS = ["run_tests", "build"]
POLICY_TOOLS = POLICY_READ + ["create_file", "edit_file", "rename_file", "delete_file", "apply_patch", "restore"] + POLICY_JOBS
GRADES = ["architect", "senior", "middle", "junior"]


# --- shared pieces --------------------------------------------------------------------------------------------------

def team_error(ctx: Context, error) -> str:
    """A known team key is shown translated; anything else is the generic team error, as on the page."""
    message = error.args[0] if isinstance(error, BaseException) and error.args else str(error)
    if isinstance(message, str) and ctx.text.has("team", message):
        return ctx.tt(message)
    if isinstance(message, str) and (ctx.text.has("desktop", message) or ctx.text.has("ui", message)):
        return ctx.text.error(message)
    return ctx.tt("teamError")


def team_call(ctx: Context, route: str, data: dict | None, done, fail=None, *, owner=None, get: bool = False) -> None:
    ctx.call("/api/team/" + route, data or {}, done, fail or (lambda e: ctx.toast(team_error(ctx, e), 6000)),
             owner=owner, method="GET" if get else "POST")


def ws_call(ctx: Context, route: str, data: dict | None, done, fail=None, *, owner=None, get: bool = False) -> None:
    ctx.call("/api/workspace/" + route, data or {}, done, fail or (lambda e: ctx.toast(team_error(ctx, e), 6000)),
             owner=owner, method="GET" if get else "POST")


def widgets(*items) -> list[QWidget]:
    """Flatten lists and drop the empty parts (None, False, '') the way the page's h() does."""
    out = []
    for item in items:
        if isinstance(item, (list, tuple)):
            out.extend(widgets(*item))
        elif isinstance(item, QWidget):
            out.append(item)
    return out


def box(*items, spacing: int = 6) -> QWidget:
    return column(*widgets(*items), spacing=spacing)


def line_of(*items) -> QWidget:
    out = row(*widgets(*items))
    return out


def text_block(text) -> QWidget:
    return label(str(text if text is not None else ""), selectable=True)


def note(text: str, warn: bool = False) -> QWidget:
    widget = label(text, selectable=True)
    widget.setStyleSheet("QLabel { border-%s: 3px solid %s; padding: 4px 8px; }" % (start_side(),
                                                                                  "#d08a00" if warn else "#6b8fd6"))
    return widget


def pre(text: str, *, ltr: bool = True, lines: int = 16) -> QPlainTextEdit:
    """Exact text the owner reviews: monospace, read-only, invisible characters made visible."""
    view = QPlainTextEdit(visible_controls(str(text)))
    view.setReadOnly(True)
    view.setFont(mono_font())
    view.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
    if ltr:
        view.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
    count = min(max(str(text).count("\n") + 1, 2), lines)
    view.setFixedHeight(view.fontMetrics().lineSpacing() * count + 14)
    return view


def json_view(value, lines: int = 16) -> QPlainTextEdit:
    return pre(json.dumps(value, ensure_ascii=False, indent=2), lines=lines)


def fold(title: str, *items, open: bool = False) -> Fold:
    return Fold(title, box(*items), open=open)


def labeled(title: str, control: QWidget) -> QWidget:
    return column(label(title, muted=True), control, spacing=2)


def grid(*cells, columns: int = 3) -> QWidget:
    holder = QWidget()
    layout = QGridLayout(holder)
    layout.setContentsMargins(0, 0, 0, 0)
    for i, cell in enumerate(widgets(*cells)):
        layout.addWidget(cell, i // columns, i % columns)
    return holder


def select(pairs, current=None) -> QWidget:
    return combo(pairs, current)


def tick(text: str, checked: bool = False) -> QCheckBox:
    widget = QCheckBox(text)
    widget.setChecked(bool(checked))
    return widget


def text_field(value: str = "", *, ltr: bool = False, placeholder: str = "", limit: int = 0) -> QLineEdit:
    field = QLineEdit(value or "")
    if ltr:
        field.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
    if placeholder:
        field.setPlaceholderText(placeholder)
    if limit:
        field.setMaxLength(limit)
    return field


def text_area(value: str = "", rows: int = 3, *, ltr: bool = False, placeholder: str = "") -> QPlainTextEdit:
    field = QPlainTextEdit(value or "")
    field.setTabChangesFocus(True)
    field.setFixedHeight(field.fontMetrics().lineSpacing() * rows + 14)
    if ltr:
        field.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        field.setFont(mono_font())
    if placeholder:
        field.setPlaceholderText(placeholder)
    return field


def lines_of(text: str) -> list[str]:
    return [x.strip() for x in text.splitlines() if x.strip()]


def names_of(text: str) -> list[str]:
    return [x for x in text.replace(",", " ").split() if x]


class Number(QLineEdit):
    """A whole number field that may be empty (no limit); `value()` checks the range like reportValidity()."""

    def __init__(self, value=None, maximum: int = 100, minimum: int = 1):
        super().__init__("" if value in (None, "") else str(value))
        self.low, self.high = minimum, maximum
        self.setValidator(QRegularExpressionValidator(QRegularExpression(r"\d{0,16}")))
        self.setMaximumWidth(160)
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

    def value(self, required: bool = True) -> int | None:
        text = self.text().strip()
        if not text:
            if required:
                raise ValueError("teamAllowance")
            return None
        number = int(text)
        if not self.low <= number <= self.high:
            raise ValueError("teamAllowance")
        return number

    def maybe(self) -> int | None:
        return self.value(required=False)


def parse_object(field: QPlainTextEdit, empty=None):
    text = field.toPlainText().strip()
    if not text:
        return {} if empty is None else empty
    try:
        return json.loads(text)
    except ValueError:
        raise ValueError("wsArgs") from None


def object_editor(value, sample) -> QPlainTextEdit:
    field = text_area(json.dumps(value, ensure_ascii=False, indent=2) if value else "", 3, ltr=True,
                      placeholder=json.dumps(sample, ensure_ascii=False))
    return field


def team_cost(ctx: Context, price) -> str:
    return ctx.tt("unknown") if price is None else "$" + usd_text(price / 1e12)


def when_text(ctx: Context, ts) -> str:
    from .desktop_library import lib_date
    return lib_date(ctx, ts)


def ws_title(ctx: Context, key: str) -> str:
    return ctx.tt("ws_" + key)


class Sheet(Dialog):
    """The page's modal(): a scrolling body whose buttons act in place. It opens window-modal without blocking, so
    background results still arrive; an error appears under the body instead of closing the sheet."""

    def __init__(self, ctx: Context, parent, title: str, *items, width: int = 640, height: int = 560):
        super().__init__(parent, title, width=width)
        self.ctx = ctx
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.scroll = Scroll(self, margins=0)
        self.body.addWidget(self.scroll, 1)
        self.problem = label("")
        self.problem.setStyleSheet("color: #c62828")
        self.problem.hide()
        self.body.addWidget(self.problem)
        self.buttons(None, ctx.t("close"))
        self.closed_handlers = []
        self.finished.connect(lambda _r: [fn() for fn in self.closed_handlers])
        self.add(*items)
        self.resize(width + 40, height)
        self.open()

    def add(self, *items) -> None:
        """Content stays at the top: widgets go before the trailing stretch."""
        layout = self.scroll.layout_
        if not layout.count() or layout.itemAt(layout.count() - 1).spacerItem() is None:
            layout.addStretch(1)
        for widget in widgets(*items):
            layout.insertWidget(layout.count() - 1, widget)

    def replace(self, *items) -> None:
        self.scroll.clear()
        self.add(*items)

    def footer(self, widget: QPushButton) -> QPushButton:
        """The sheet's main action, pinned beside Close so a long exact text never hides it."""
        from PySide6.QtWidgets import QDialogButtonBox
        self.box.addButton(widget, QDialogButtonBox.ButtonRole.ActionRole)
        return widget

    def fail(self, error) -> None:
        self.problem.setText(team_error(self.ctx, error))
        self.problem.show()

    def action(self, text: str, handler, *, primary: bool = False, danger: bool = False) -> QPushButton:
        """A button whose handler may raise a team key (a bad field) or start a call; errors show in the sheet."""
        widget = button(text, primary=primary, danger=danger)

        def run():
            self.problem.hide()
            try:
                handler(widget)
            except Exception as error:  # noqa: BLE001 — shown to the owner, never swallowed silently
                widget.setEnabled(True)
                self.fail(error)
        widget.clicked.connect(lambda _=False: run())
        return widget

    def call(self, route: str, data: dict | None, done, *, sender: QWidget | None = None, get: bool = False,
             workspace: bool = False) -> None:
        if sender is not None:
            sender.setEnabled(False)

        def ok(result):
            if sender is not None:
                sender.setEnabled(True)
            try:
                done(result)
            except Exception as error:  # noqa: BLE001
                self.fail(error)

        def bad(error):
            if sender is not None:
                sender.setEnabled(True)
            self.fail(error)
        (ws_call if workspace else team_call)(self.ctx, route, data, ok, bad, owner=self, get=get)


def team_card(ctx: Context, item: dict, parent=None) -> QWidget:
    """A connection as the page's teamCard(): model, transport, proof of the tool protocol, scope and sign-in."""
    cli = item.get("transport") == "cli"

    def proof_text(evidence):
        out = ctx.tt("toolProtocol") + " · " + ctx.tt("proof_" + str(evidence.get("protocol")))
        return out + (" · " + when_text(ctx, evidence["checked"]) if evidence.get("checked") else "")
    proof = text_block(proof_text(item["proof"])) if item.get("proof") else None

    def probed(value):
        item["proof"] = value
        if proof is not None:
            proof.setText(proof_text(value))
    status = label(ctx.tt(str(item.get("status", ""))), wrap=False)
    status.setProperty("badge", True)
    parts = [line_of(label(item.get("name", ""), bold=True, wrap=False), status),
             label(" · ".join(str(x) for x in (item.get("model"), item.get("effort"), item.get("transport"),
                                               item.get("platform"), item.get("installed")) if x))]
    if item.get("destination"):
        path = label(item["destination"], selectable=True)
        path.setFont(mono_font())
        path.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        parts.append(path)
    parts.append(label(ctx.tt("noCli" if cli else "neutral"), muted=True))
    if not cli and item.get("proof"):
        parts += [proof, row(button(ctx.tt("probe"), lambda: team_probe(ctx, parent, {"profile": item["id"]}, probed)))]
    if not cli and item.get("rule"):
        parts.append(label(api_scope(ctx, item["rule"])))
    if not cli and item.get("transport") != "demo":
        parts.append(label(ctx.tt("resultUnknown"), muted=True))
    if item.get("evidence"):
        parts.append(label(ctx.tt("verifiedReply") + " · " + when_text(ctx, item["evidence"]), muted=True))
    if cli:
        auth = item.get("auth")
        parts.append(label(ctx.tt("auth") + " · " + (ctx.tt("unknown") if auth is None else
                                                     ctx.t("signedIn") if auth else ctx.t("signedOut"))))
    elif item.get("remaining") is not None:
        parts.append(label(ctx.tt("remaining") + " · " + str(item["remaining"])))
    if cli and item.get("update"):
        parts.append(row(button(release_summary(ctx, item["update"]), lambda: open_updates(ctx, parent))))
    return card(*parts)


def team_probe(ctx: Context, parent, data: dict, on_result=None) -> None:
    """Check a connection's tool protocol: the exact request first, one call on Send, then the next step."""
    def shown(request):
        sheet = Sheet(ctx, parent, ctx.tt("probe") + " · " + ctx.tt("probe_" + str(request.get("step"))),
                      note(ctx.tt("probeHelp"), True), team_card(ctx, request["card"], parent),
                      text_block(ctx.tt("reservation") + " · " + team_cost(ctx, request.get("reserve"))),
                      text_block(request.get("prompt", "")))

        def send(b):
            def sent(result):
                after = result.pop("next", None)
                sheet.replace(json_view(result))
                if result.get("evidence") and on_result:
                    on_result(result["evidence"])
                if after:
                    sheet.add(sheet.action(ctx.tt("preview"), lambda _b: (team_probe(ctx, parent, {"next": after},
                                                                                     on_result), sheet.close()),
                                           primary=True))
            sheet.call("probe", {"token": request["token"]}, sent, sender=b)
        sheet.add(sheet.action(ctx.tt("simulate" if ctx.meta.get("demo") else "send"), send, primary=True))
    team_call(ctx, "probe-preview", data, shown, owner=parent)


def local_report(ctx: Context, state: dict) -> str:
    """The plain-text report the owner can save; the same lines as the page's localReport()."""
    tt = ctx.tt
    run, usage, delivery = state["run"], state["usage"], state.get("delivery")
    lines = [state["name"], run["id"], tt(run["status"]), "", tt("objective"), run["objective"],
             tt("exclusions"), run.get("exclusions") or "—", "", tt("checklist")]
    first = run["submissions"].get("S1") or {}
    for ident, criterion in run["criteria"].items():
        proof = (state.get("coverage") or {}).get(ident)
        lines += [ident + " · " + criterion, (first.get("evidence") or {}).get(ident) or tt("unverified")]
        if proof:
            lines += [", ".join(proof["assignments"]) + " · " + (proof.get("source") or run["id"]),
                      tt(proof["reason"]) if proof.get("reason") else ""]
    lines += ["", tt("report"), first.get("report") or tt("unfinished")]
    if delivery:
        lines += [delivery["version"], tt("review") + " · " + tt(delivery["review"])]
        for seat, item in run["submissions"].items():
            if item.get("verdict"):
                lines.append(seat + " · " + tt(item["verdict"]) + " · " + str(item.get("evidence")))
        for finding in run["findings"]:
            decision = next((r for r in run["resolutions"] if r["version"] == delivery["version"]
                             and r["key"] == finding["id"]), None)
            lines += [finding["id"] + " · " + finding["criterion"] + " · " + finding["evidence"],
                      tt("waived" if decision["waive"] else "rechecked") + " · " + decision["reason"] if decision
                      else tt("hold")]
    lines += ["", tt("usage") + " · " + str(usage["calls"]), tt("tokens") + " · " + str(usage["tokens"]),
              tt("unknownUsage") + " · " + str(usage["unknown"]),
              tt("cost") + " · " + team_cost(ctx, None if usage["unpriced"] == usage["calls"] else usage["cost"]),
              tt("unpriced") + " · " + str(usage["unpriced"]), "", tt("nextStep")]
    if run["status"] == "paused":
        lines.append(tt("pausedHint"))
    for seat, mode in state["ready"]:
        lines.append(seat + " · " + tt(mode))
    for item in run["objections"]:
        if not item.get("resolution"):
            lines.append(item["seat"] + " · " + tt("objection"))
    if state.get("ownerVote"):
        lines.append(tt("vote"))
    if state.get("resources"):
        lines += [tt("policyCapacity"), json.dumps(state["resources"], ensure_ascii=False)]
    if run.get("selection"):
        lines += [tt("selected"), run["selection"]["key"], run["selection"]["version"]]
    for entry in run.get("sources") or []:
        if entry.get("workspace"):
            lines += [tt("workspace"), entry["workspace"], entry["version"]]
    for x in (run.get("candidatesByCopy") or {}).values():
        for a in x.get("artifacts") or []:
            lines.append(a["snapshot"] + " · " + a["sha256"])
    for ident in list(run.get("frozen") or []) + [i for ids in (run.get("holds") or {}).values() for i in ids]:
        lines.append(tt("hold") + " · " + ident)
    for seat, x in (run.get("signals") or {}).items():
        lines.append(seat + " · " + tt(x["reason"]))
    if delivery and delivery.get("ready") and not delivery.get("accepted") and run["status"] != "stopped":
        lines.append(tt("accept"))
    return "\n".join(lines)


def save_report(ctx: Context, parent, state: dict) -> None:
    save_bytes(ctx, parent, "Tablerond-" + state["run"]["id"] + ".txt", local_report(ctx, state).encode("utf-8"))


def source_fold(ctx: Context, item: dict) -> QWidget:
    title = (ctx.tt("decision") + " · " + item["text"][:90]) if str(item.get("source", "")).startswith("D") \
        else item.get("name", "")
    return fold(title, text_block(item.get("text", "")))


# --- statistics, forecast, insights, observer, inbox -----------------------------------------------------------

def stat_value(ctx: Context, n) -> str:
    if n is None:
        return ctx.tt("unknown")
    if isinstance(n, float) and not n.is_integer():
        return f"{n:.3f}"
    return str(int(n)) if isinstance(n, float) else str(n)


def stat_range(ctx: Context, values, fmt=None) -> str:
    fmt = fmt or (lambda n: stat_value(ctx, n))
    return " – ".join(ctx.tt("unknown") if n is None else fmt(n) for n in values) if values else ctx.tt("unknown")


def stats(ctx: Context, rows, *, translate: bool = True) -> QWidget:
    cells = []
    for key, value in rows:
        big = label(value if isinstance(value, str) else stat_value(ctx, value), bold=True, wrap=False)
        font = big.font()
        font.setPointSizeF(font.pointSizeF() * 1.25)
        big.setFont(font)
        cells.append(column(big, label(ctx.tt(key) if translate else key, muted=True), spacing=0))
    return grid(*cells, columns=min(max(len(cells), 1), 5))


def forecast_view(ctx: Context, value: dict | None) -> QWidget:
    if not value:
        return note(ctx.tt("needSamples"))
    return box(stats(ctx, [("usage", stat_range(ctx, value["calls"])),
                           ("cost", stat_range(ctx, value["cost"], lambda n: team_cost(ctx, n))),
                           ("tokens", stat_range(ctx, value["tokens"])), ("seconds", stat_range(ctx, value["seconds"])),
                           ("waiting", stat_range(ctx, value["waiting"]))]),
               text_block(ctx.tt("samples") + " · " + str(value["samples"]) + " · " +
                          ctx.tt("mem_" + str(value["confidence"]))),
               note(ctx.tt("forecastHint")), [note(ctx.tt(k), True) for k in value.get("risks") or []])


def usage_panel(ctx: Context, data: dict) -> QWidget:
    return stats(ctx, [("usage", data["calls"]), ("tokens", data["tokens"]), ("unknownUsage", data["unknown"]),
                       ("cost", team_cost(ctx, None if data["unpriced"] == data["calls"] else data["cost"])),
                       ("unpriced", data["unpriced"]), ("personSeconds", data.get("participantSeconds")),
                       ("activeSeconds", data.get("activeSeconds"))])


def team_insights(ctx: Context, parent, state: dict) -> None:
    analytics, run = state["analytics"], state["run"]
    actual, latest = analytics["actual"], analytics["latest"]
    sheet = Sheet(ctx, parent, ctx.tt("insights"), text_block(state["name"] + " · " + run["id"]),
                  usage_panel(ctx, actual),
                  stats(ctx, [("seconds", actual.get("elapsed")), ("waiting", actual.get("waiting")),
                              ("limit_returns", actual.get("returns")),
                              ("firstPass", f"{latest.get('firstPass')} / {latest.get('samples')}")]),
                  fold(ctx.tt("forecastStart"), forecast_view(ctx, analytics.get("initial"))),
                  fold(ctx.tt("forecastNow"), forecast_view(ctx, latest)),
                  note(ctx.tt("estimateHint")), [text_block(ctx.tt(k)) for k in analytics.get("recommendations") or []])
    for dimension, groups in analytics["groups"].items():
        sheet.add(fold(ctx.tt("by_" + dimension), [box(label(ctx.tt(name) if dimension in ("purpose", "effort")
                                                             else name, bold=True), usage_panel(ctx, value))
                                                   for name, value in groups.items()]))
    if run.get("optimization"):
        sheet.add(fold(ctx.tt("optimize"), json_view(run["optimization"])))
    if run.get("staffingHistory"):
        sheet.add(fold(ctx.tt("fallback"), json_view(run["staffingHistory"])))
    for ident, cohort in (analytics.get("alternatives") or {}).items():
        sheet.add(fold(ctx.tt("alternatives") + " · " + ident,
                       json_view(cohort["recommendation"]) if cohort.get("recommendation")
                       else note(ctx.tt("evidenceLimit")), [json_view(r) for r in cohort.get("rows") or []]))
    sheet.add(fold(ctx.tt("policy_operations"), json_view(run.get("operations") or [])))


def seat_status(state: dict, seat_id: str) -> str:
    run = state["run"]
    held = seat_id in run["frozen"] or any(seat_id in scope for scope in (run.get("holds") or {}).values())
    if held:
        return "frozen"
    if run["submissions"].get(seat_id):
        return "submitted"
    if any(a["seat"] == seat_id and a["status"] == "active" for a in run["attempts"]):
        return "active"
    return "ready" if any(s == seat_id for s, _ in state["ready"]) else "unfinished"


def team_observer(ctx: Context, parent, state: dict) -> None:
    run, analytics = state["run"], state["analytics"]

    def person(seat):
        inputs = [s["id"] for s in run["seats"].values() if s["parent"] == seat["id"]]
        outcome = run["submissions"].get(seat["id"])
        spent = analytics["groups"]["member"].get(seat["id"])
        return fold(" · ".join([seat["id"], ctx.tt(seat["grade"]), seat.get("profile", ""),
                                ctx.tt(seat_status(state, seat["id"]))]),
                    text_block(ctx.tt("manager") + " · " + seat["parent"] + "\n" + (seat.get("task") or "")),
                    text_block(ctx.tt("after") + " · " + ", ".join(dict.fromkeys(inputs + (seat.get("after") or [])))),
                    spent and usage_panel(ctx, spent),
                    json_view([a for a in run["attempts"] if a["seat"] == seat["id"]]), outcome and json_view(outcome))

    def reason(event):
        attempt = next((a for a in run["attempts"] if a["id"] == event.get("attempt")), None)
        detail = run["decisions"][event["decision"]] if isinstance(event.get("decision"), int) \
            and event["decision"] < len(run["decisions"]) else None
        why = event.get("reason") or (detail or {}).get("reason") or (attempt or {}).get("error") or ctx.tt("unknown")
        return fold(" · ".join([when_text(ctx, event["time"]), str(event.get("actor", "")), ctx.tt(event["action"])]),
                    text_block(ctx.tt("reason") + " · " + why),
                    json_view({"event": event, "decision": detail, "usage": (attempt or {}).get("usage"),
                               "evidence": (attempt or {}).get("reply")}))
    Sheet(ctx, parent, ctx.tt("observe"), text_block(state["name"] + " · " + run["id"]), note(ctx.tt("observeHint")),
          stats(ctx, list(analytics["inbox"].items())), text_block(run["objective"]),
          [person(s) for s in run["seats"].values()],
          fold(ctx.tt("memoryTitle"), json_view(run.get("memory") or [])),
          fold(ctx.tt("review"), json_view(run.get("candidates")), json_view(run.get("findings"))),
          fold(ctx.tt("meetings"), json_view(run.get("meetings"))),
          fold(ctx.tt("ws_compare"), json_view(run.get("comparisonHistory") or [])),
          fold(ctx.tt("coverage"), json_view(state.get("coverage"))),
          fold(ctx.tt("policy_operations"), json_view(run.get("operations") or [])),
          fold(ctx.tt("decisions"), json_view(run["decisions"])),
          fold(ctx.tt("why"), [reason(e) for e in reversed(run["events"])]), height=640)


INBOX_SEEN: dict[str, int] = {}


def notify_mode(ctx: Context, key: str) -> str:
    return str(ctx.settings.value("team-notify/" + key, "group")) if ctx.settings is not None else "group"


def team_inbox(ctx: Context, parent, state: dict, focus) -> None:
    analytics, run = state["analytics"], state["run"]
    display = []
    for key, value in analytics["inbox"].items():
        def chosen(mode, key=key):
            if ctx.settings is not None:
                ctx.settings.setValue("team-notify/" + key, mode)
        display.append(labeled(ctx.tt(key) + " · " + str(value),
                               combo([(k, ctx.tt("notify_" + k)) for k in ("now", "group", "log")],
                                     notify_mode(ctx, key), chosen)))
    delivery = state.get("delivery") or {}
    open_findings = [f for f in run["findings"] if not any(r["version"] == delivery.get("version") and
                                                          r["key"] == f["id"] for r in run["resolutions"])]
    sheet = Sheet(ctx, parent, ctx.tt("inbox"))

    def go(seat):
        return button(seat, lambda: (sheet.close(), focus(seat)))
    grouped: dict[str, list] = {}
    for item in (run.get("receipts") or {}).values():
        if item["outcome"]["status"] == "needsOwner":
            name = json.dumps([item["request"]["action"], item["request"].get("arguments")], sort_keys=True)
            grouped.setdefault(name, []).append(item)
    sheet.add(note(ctx.tt("inboxHint")), grid(*display, columns=3),
              [fold(rows[0]["request"]["action"] + " × " + str(len(rows)), json_view(rows[0]["request"].get("arguments")),
                    line_of([go(a) for a in dict.fromkeys(r["actor"] for r in rows)])) for rows in grouped.values()],
              [line_of(go(i), note(ctx.tt(s["reason"]), True)) for i, s in (run.get("signals") or {}).items()],
              [line_of(go(f["seat"]), note(f["criterion"] + " · " + f["evidence"], True)) for f in open_findings],
              [note(o["seat"] + " · " + o["conflict"], True) for o in run["objections"] if not o.get("resolution")],
              fold(ctx.tt("history"), json_view(run["events"])))


def inbox_button(ctx: Context, parent, state: dict, focus) -> QPushButton:
    """The inbox summary; a count set to "now" raises a notification once per increase."""
    parts = []
    for key, count in state["analytics"]["inbox"].items():
        mode = notify_mode(ctx, key)
        marker = state["run"]["id"] + "/" + key
        if count and mode == "now" and INBOX_SEEN.get(marker, 0) < count:
            ctx.notify(state["name"], ctx.tt(key) + " · " + str(count))
        INBOX_SEEN[marker] = count
        if count and (mode != "log" or key in ("decision", "critical")):
            parts.append(ctx.tt(key) + " " + str(count))
    return button(ctx.tt("inbox") + (" · " + " / ".join(parts) if parts else ""),
                  lambda: team_inbox(ctx, parent, state, focus))
