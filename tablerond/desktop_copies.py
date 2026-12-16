"""Working copies in the desktop window: the isolated Git or plain copies of a project that a chat or a Team seat
works in. One sheet per binding, as web/workspaces.js: create from an exact preflight, run a model turn or one
manual tool request, review compare/export/keep/apply/drop with the full paged diff, merge copies, rebind a
checkpoint snapshot and inspect artifacts. Every grant lives on the server and expires on restart."""
from __future__ import annotations

import json
import secrets

from PySide6.QtWidgets import QWidget

from .desktop_chat_tools import save_bytes
from .desktop_team_tools import (POLICY_JOBS, POLICY_READ, Number, Sheet, box, fold, grid, json_view, labeled,
                                 line_of, lines_of, note, pre, select, team_card, team_cost, team_error,
                                 text_area, text_block, text_field, tick, when_text, ws_title)
from .desktop_team_records import rebind_archive
from .desktop_widgets import Context, button, label, row


def ws_args(name: str, path: str, state: dict) -> dict:
    """The page's argument template for a manual request; the owner edits it before Execute."""
    file = (state.get("files") or {}).get(path)
    version = (file or {}).get("sha256", "")
    templates = {"list_files": {}, "read_file": {"path": path}, "get_diff": {"base": "V1"},
                 "search_code": {"query": ""}, "build": {"profile": "source"}, "run_tests": {"profile": "checks"},
                 "restore": {"checkpoint": "V1", "paths": [path]}, "create_file": {"path": path, "text": ""},
                 "rename_file": {"path": path, "version": version, "destination": ""},
                 "delete_file": {"path": path, "version": version},
                 "edit_file": {"path": path, "version": version, "match": "", "text": ""}}
    if name in templates:
        return templates[name]
    operation = "edit_file" if file else "create_file"
    return {"changes": [{"operation": operation, "arguments": ws_args(operation, path, state)}]}


class Copies:
    """The working copies sheet of one binding ({"chat": key} or {"team", "run", "seat"})."""

    def __init__(self, ctx: Context, parent, binding: dict, refresh=None, can_create: bool = True):
        self.ctx, self.binding, self.can_create = ctx, binding, can_create
        self.catalog: dict = {}
        self.sheet = Sheet(ctx, parent, ctx.tt("workspace"), width=720, height=640)
        if refresh:
            self.sheet.closed_handlers.append(refresh)
        self.home()

    # --- the list of copies -------------------------------------------------------------------------------------
    def home(self) -> None:
        ctx, tt = self.ctx, self.ctx.tt

        def shown(catalog):
            self.catalog = catalog
            self.sheet.replace(note(tt("wsIntro")), text_block(tt("wsConsent")) if catalog.get("enabled")
                               else note(tt("wsDisabled"), True))
            if catalog.get("enabled") and self.can_create:
                self.sheet.add(line_of(button(tt("wsCreate"), self.setup, primary=True),
                                       button(tt("wsMerge"), self.combine),
                                       button(tt("archiveBind"), lambda: rebind_archive(ctx, self.sheet, self.binding,
                                                                                        self.show))))
            for copy in catalog.get("copies") or []:
                self.sheet.add(row(button(" · ".join([ws_title(ctx, copy["kind"]), str(copy["current"]),
                                                      ws_title(ctx, copy["status"]), when_text(ctx, copy["created"])]),
                                          lambda c=copy: self.show(c["id"]))))
        self.sheet.call("index", {"binding": self.binding}, shown, workspace=True)

    def back(self) -> QWidget:
        return button("← " + self.ctx.tt("workspace"), self.home)

    # --- create ------------------------------------------------------------------------------------------------------
    def setup(self) -> None:
        ctx, tt, catalog = self.ctx, self.ctx.tt, self.catalog
        paths = text_area("", 3, ltr=True, placeholder="notes.txt\nsrc/example.py")
        write = text_area("", 2, ltr=True, placeholder="src/example.py")
        policy = catalog.get("policy")
        if policy:
            paths.setPlainText("\n".join(policy.get("paths") or []))
        picks: dict[str, object] = {}
        groups = [POLICY_READ, [k for k in catalog.get("tools") or [] if k not in POLICY_READ and k not in POLICY_JOBS],
                  POLICY_JOBS]
        tool_rows = []
        for group in groups:
            ticks = []
            for name in group:
                field = tick(ws_title(ctx, name), group is POLICY_READ and (not policy or name in policy.get("tools", [])))
                picks[name] = field
                ticks.append(field)
            tool_rows.append(grid(*ticks))
        tests_box = box()
        entries: list = []

        def add_test():
            check = select([(k, ws_title(ctx, k)) for k in ("exists", "absent", "contains", "exact", "json")], "exists")
            path = text_field(ltr=True, placeholder="notes.txt")
            expected = text_area("", 2, ltr=True)
            value = labeled(tt("wsExpected"), expected)
            holder = box()

            def get():
                out = {"check": check.currentData(), "path": path.text().strip()}
                if not value.isHidden():
                    out["expected"] = expected.toPlainText()
                return out

            def remove():
                entries.remove(get)
                holder.deleteLater()
            holder.layout().addWidget(line_of(labeled(tt("wsPath"), path), labeled(tt("check"), check),
                                              button(ctx.t("remove"), remove)))
            holder.layout().addWidget(value)
            check.currentIndexChanged.connect(lambda _i: value.setVisible(check.currentData() in ("contains", "exact")))
            value.setVisible(False)
            entries.append(get)
            tests_box.layout().addWidget(holder)
            if "run_tests" in picks:
                picks["run_tests"].setChecked(True)

        def preview(b):
            data = {"binding": self.binding, "paths": lines_of(paths.toPlainText()),
                    "write": lines_of(write.toPlainText()), "tools": [k for k, v in picks.items() if v.isChecked()],
                    "tests": [fn() for fn in entries]}

            def planned(plan):
                title = tt("wsCreate") + " · " + ws_title(ctx, plan["kind"])
                check = Sheet(ctx, self.sheet, title, note(tt("wsIsolation")),
                              text_block(plan["source"] + "\n→ " + plan["destination"]),
                              text_block(tt("wsBase") + " · " + str(plan["base"])),
                              text_block(" · ".join(ws_title(ctx, k) for k in plan["tools"])),
                              text_block(tt("wsRead") + "\n" + "\n".join(plan["paths"])),
                              text_block(tt("wsWrite") + "\n" + ("\n".join(plan["write"]) or "—")),
                              plan.get("excluded") and note(tt("wsExcluded") + "\n" + "\n".join(plan["excluded"]), True),
                              plan.get("crlf") and note(tt("wsEndings") + "\n" + "\n".join(plan["crlf"])),
                              fold(tt("wsManifest"), json_view(plan["manifest"])),
                              plan.get("tests") and json_view(plan["tests"]), note(tt("wsConsent")),
                              [team_card(ctx, c, self.sheet) for c in catalog.get("cards") or []])
                check.add(check.action(title, lambda b2: check.call(
                    "create", {"token": plan["token"], "kind": plan["kind"]},
                    lambda out: (check.close(), self.show(out["id"])), sender=b2, workspace=True), primary=True))
            self.sheet.call("preflight", data, planned, sender=b, workspace=True)
        self.sheet.replace(line_of(self.back(), label(tt("wsCreate"), bold=True)), note(tt("wsScope")),
                           labeled(tt("wsRead"), paths), labeled(tt("wsWrite"), write),
                           label(tt("wsTools"), bold=True), tool_rows, note(tt("wsChecks")), tests_box,
                           line_of(button(tt("wsAddTest"), add_test), self.sheet.action(tt("preview"), preview,
                                                                                         primary=True)))

    # --- one copy ---------------------------------------------------------------------------------------------------
    def show(self, ident: str, receipt=None) -> None:
        self.sheet.call("view", {"id": ident}, lambda state: self.render(state, receipt), get=True, workspace=True)

    def render(self, state: dict, receipt=None) -> None:
        ctx, tt, sheet = self.ctx, self.ctx.tt, self.sheet
        ident = state["id"]

        def reload(result=None):
            self.show(ident, result)

        def review(action):
            return button(ws_title(ctx, action), lambda: self.review(state, action, reload), danger=action == "drop")
        status = label(ws_title(ctx, state["status"]), wrap=False)
        status.setProperty("badge", True)
        sheet.replace(line_of(self.back(), label(ws_title(ctx, state["kind"]) + " · " + str(state["current"]), bold=True),
                              status, button(tt("refresh"), reload)),
                      text_block(state.get("branch") or state.get("source") or ""),
                      text_block(tt("wsCopyID") + " · " + ident),
                      fold(tt("wsManifest"), text_block(state.get("destination", "")),
                           state.get("integration") and json_view(state["integration"]),
                           text_block(" · ".join(ws_title(ctx, k) for k in state["tools"])),
                           text_block(tt("wsWrite") + "\n" + "\n".join(state.get("write") or [])),
                           json_view(state.get("files")), json_view(state.get("tests"))),
                      fold(tt("wsHistory") + " · " + str(len(state.get("events") or [])), json_view(state.get("events"))),
                      fold(tt("wsBase") + " · " + tt(str((state.get("baseline") or {}).get("status"))),
                           json_view(state.get("baseline")), [json_view(c) for c in state.get("checks") or []]))
        if state.get("problem"):
            sheet.add(note(tt(state["problem"]), True))
        if receipt:
            sheet.add(json_view(receipt))
        exchange = state.get("exchange")
        if exchange:
            sheet.add(note(tt(exchange["error"]), True) if exchange.get("error") else text_block(exchange.get("report", "")),
                      fold(tt("wsExchange"), json_view(exchange)))
        if state.get("approval") and state.get("enabled") and self.can_create:
            sheet.add(note(tt("wsApproval")), json_view((exchange or {}).get("request")),
                      line_of(sheet.action(tt("wsExecute"), lambda b: sheet.call(
                          "confirm", {"token": state["approval"]}, reload, sender=b, workspace=True)),
                          sheet.action(ctx.t("stop"), lambda b: sheet.call("stop", {"id": ident}, lambda _r: reload(),
                                                                           sender=b, workspace=True), danger=True)))
        if state.get("pending"):
            sheet.add(note(tt("wsPending"), True), line_of(
                sheet.action(ctx.t("stop"), lambda b: sheet.call("stop", {"id": ident}, lambda _r: None, sender=b,
                                                                 workspace=True), danger=True),
                sheet.action(tt("recover"), lambda b: sheet.call("recover", {"id": ident, "revision": state["revision"]},
                                                                 lambda _r: reload(), sender=b, workspace=True))))
        elif state["status"] == "applied":
            sheet.add(line_of(review("compare"), review("export"), review("drop")))
        elif state["status"] == "open" and not state.get("problem"):
            if state.get("enabled") and self.can_create:
                sheet.add(self.model_turn(state, reload), self.manual(state, reload))
            if state.get("harnessChanges"):
                sheet.add(note(tt("wsSuiteChanges"), True),
                          fold(tt("wsHistory"), json_view(state["harnessChanges"]), json_view(state.get("harnessReview") or {})),
                          row(review("verifySuite")))
            if self.binding.get("team"):
                sheet.add(note(tt("wsTeamHelp")), line_of(review("offer"), review("handback"), review("submit"),
                                                          review("withdraw")))
            sheet.add(line_of(review("compare"), review("export"), state["kind"] == "git" and review("keep"),
                              review("drop")))
            manifest, files = state.get("manifest") or {}, state.get("files") or {}
            changed = [p for p in dict.fromkeys(list(manifest) + list(files))
                       if (manifest.get(p) or {}).get("sha256") != (files.get(p) or {}).get("sha256")]
            options = []
            for path in changed:
                box_ = tick(path, True)
                box_.setEnabled(not self.binding.get("team"))
                options.append((path, box_))

            def selected():
                return [p for p, b in options if b.isChecked()]
            if options:
                sheet.add(fold(tt("ws_apply"), [b for _, b in options], line_of(
                    state.get("enabled") and "run_tests" in state["tools"] and
                    button(tt("ws_check"), lambda: self.review(state, "check", reload, selected())),
                    button(tt("preview"), lambda: self.review(state, "apply", reload, selected()), primary=True))))
        if state.get("transfers"):
            sheet.add(fold(tt("wsTransfers"), json_view(state["transfers"])))
        for item in state.get("artifacts") or []:
            sheet.add(fold("ZIP · " + item["snapshot"] + " · " + str(item["size"]) + " B", json_view(item), line_of(
                button(tt("wsInspect"), lambda i=item: self.inspect(state, i, reload)),
                button(tt("wsDownload"), lambda i=item: self.download(ident, i)))))

    def download(self, ident: str, item: dict) -> None:
        self.ctx.run(lambda: self.ctx.backend.artifact({"id": ident, "artifact": item["id"]}),
                     lambda data: save_bytes(self.ctx, self.sheet, "Tablerond-" + item["id"] + ".zip", data),
                     self.sheet.fail, owner=self.sheet)

    def manual(self, state: dict, reload) -> QWidget:
        ctx, tt = self.ctx, self.ctx.tt
        tools = state["tools"]
        operation = select([(k, ws_title(ctx, k)) for k in tools], "read_file" if "read_file" in tools else tools[0])
        path = select([(p, p) for p in state.get("paths") or []], next(iter(state.get("files") or {}), None))
        args = text_area("", 5, ltr=True)

        def refresh():
            args.setPlainText(json.dumps(ws_args(operation.currentData(), path.currentData() or "", state), indent=2,
                                         ensure_ascii=False))
        operation.currentIndexChanged.connect(lambda _i: refresh())
        path.currentIndexChanged.connect(lambda _i: refresh())
        refresh()

        def execute(b):
            try:
                values = json.loads(args.toPlainText())
            except ValueError:
                raise ValueError("wsArgs") from None
            self.sheet.call("execute", {"id": state["id"], "revision": state["revision"],
                                        "request": {"request_id": secrets.token_hex(12), "snapshot": state["current"],
                                                    "tool": operation.currentData(), "arguments": values}},
                            reload, sender=b, workspace=True)
        return fold(tt("wsManual"), grid(labeled(tt("wsTools"), operation), labeled(tt("wsPath"), path), columns=2),
                    labeled(tt("wsArgs"), args), row(self.sheet.action(tt("wsExecute"), execute)))

    def model_turn(self, state: dict, reload) -> QWidget:
        ctx, tt = self.ctx, self.ctx.tt
        cards = self.catalog.get("cards") or []
        if not cards:
            return note(tt("wsNoModel"))
        profile = select([(c["id"], c["name"] + " · " + str(c.get("model"))) for c in cards], cards[0]["id"])
        task = text_area("", 2)
        native = tick(tt("wsNative"))

        def preview(b):
            data = {"id": state["id"], "revision": state["revision"], "profile": profile.currentData(),
                    "note": task.toPlainText(), "native": native.isChecked()}

            def planned(request):
                dlg = Sheet(ctx, self.sheet, tt("exact"), team_card(ctx, request["card"], self.sheet),
                            text_block(tt("reservation") + " · " + team_cost(ctx, request.get("reserve"))),
                            note(tt("wsConsent")), request.get("functions") and json_view(request["functions"]),
                            pre(request["prompt"], ltr=False, lines=24))
                stop = dlg.action(ctx.t("stop"), lambda b2: dlg.call("stop", {"id": state["id"]}, lambda _r: None,
                                                                     workspace=True), danger=True)
                stop.hide()

                def send(b2):
                    b2.hide()
                    stop.show()

                    def sent(result):
                        dlg.close()
                        reload()
                        if result.get("token"):
                            confirm = Sheet(ctx, self.sheet, ws_title(ctx, result["request"]["tool"]) + " · " +
                                            str(state["current"]), note(tt("wsApproval")), json_view(result["request"]))
                            confirm.add(confirm.action(tt("wsExecute"), lambda b3: confirm.call(
                                "confirm", {"token": result["token"]}, lambda receipt: (confirm.close(), reload(receipt)),
                                sender=b3, workspace=True), primary=True))
                    dlg.call("dispatch", {"token": request["token"]}, sent, workspace=True)
                dlg.footer(stop)
                dlg.footer(dlg.action(tt("simulate" if ctx.meta.get("demo") else "send"), send, primary=True))
            self.sheet.call("preview", data, planned, sender=b, workspace=True)
        repeat = self.binding.get("team") and button(tt("wsRepeat"), lambda: self.repeat(
            state, profile.currentData(), task.toPlainText(), reload, native.isChecked()))
        return box(labeled(tt("profile"), profile), labeled(tt("wsTask"), task), native,
                   line_of(self.sheet.action(tt("exact"), preview, primary=True), repeat))

    def repeat(self, state: dict, profile: str, task: str, reload, native: bool) -> None:
        """Repeated turns within the granted scope; each step's evidence is shown, Stop ends the loop."""
        ctx, tt = self.ctx, self.ctx.tt
        calls, seconds = Number(2, 50), Number(120, 600, 10)
        tools = [(k, tick(ws_title(ctx, k), k in POLICY_READ)) for k in state["tools"]]
        dlg = Sheet(ctx, self.sheet, tt("wsRepeat"), note(tt("repeatHint"), True),
                    grid(labeled(tt("max"), calls), labeled(tt("batchSeconds"), seconds), columns=2),
                    grid(*[b for _, b in tools]))

        def preview(b):
            data = {"id": state["id"], "revision": state["revision"], "profile": profile, "note": task, "native": native,
                    "calls": calls.value(), "seconds": seconds.value(), "tools": [k for k, t in tools if t.isChecked()]}

            def planned(request):
                review = Sheet(ctx, dlg, tt("wsRepeat"), team_card(ctx, request["card"], dlg), note(tt("repeatHint"), True),
                               json_view(data), json_view(request.get("checks")),
                               request.get("functions") and json_view(request["functions"]),
                               pre(request["prompt"], ltr=False, lines=20))
                flags = {"stopped": False}

                def stop(_b=None):
                    if not flags["stopped"]:
                        flags["stopped"] = True
                        ctx.call("/api/workspace/stop", {"id": state["id"]}, None, lambda e: None)

                def start(b2):
                    review.closed_handlers.append(stop)
                    status = box()
                    review.replace(review.action(ctx.t("stop"), stop, danger=True), status)

                    def step(token):
                        if not token or flags["stopped"] or not review.isVisible():
                            dlg.close()
                            reload()
                            return

                        def done(out):
                            following = out.pop("next", None)
                            pending = out.pop("token", None)
                            status.layout().addWidget(json_view(out))
                            if pending and not out.get("held"):
                                review.add(review.action(tt("wsExecute"), lambda b3: review.call(
                                    "confirm", {"token": pending}, lambda r: (review.close(), reload(r)),
                                    sender=b3, workspace=True), primary=True))
                            step(following)

                        def failed(error):
                            status.layout().addWidget(note(team_error(ctx, error), True))
                            dlg.close()
                            reload()
                        ctx.call("/api/workspace/repeat", {"token": token}, done, failed, owner=review)
                    step(request["token"])
                review.add(review.action(tt("batchStart"), start, primary=True))
            dlg.call("repeat-preview", data, planned, sender=b, workspace=True)
        dlg.add(dlg.action(tt("preview"), preview, primary=True))

    def review(self, state: dict, action: str, reload, paths=None) -> None:
        """The exact result of compare/export/keep/apply/drop/…, paged; the final button decides."""
        ctx, tt = self.ctx, self.ctx.tt
        dlg = Sheet(ctx, self.sheet, ws_title(ctx, action), width=760, height=680)

        def load(query):
            def shown(out):
                page = out["page"]
                reason = text_area("", 3)
                target = out.get("branch") if out.get("branch") and action == "keep" else out.get("destination")
                content = page.get("content") or ""
                dlg.replace(note(ws_title(ctx, action) + " · " + str(out.get("current"))), text_block(target or ""),
                            text_block("\n".join(out.get("paths") or [])),
                            out.get("ownerChanges") and note(tt("wsOwnerChanges") + "\n" + "\n".join(out["ownerChanges"]),
                                                             True),
                            out.get("conflicts") and note(tt("wsConflict") + "\n" + "\n".join(out["conflicts"]), True),
                            out.get("harness") and fold(tt("wsSuiteChanges"), json_view(out["harness"])),
                            out.get("matches") is False and note(tt("wsProjected"), True),
                            out.get("checks") and json_view(out["checks"]),
                            label(f"{page['offset']} – {page['offset'] + len(content)} / {page['total']}", muted=True),
                            pre(content or tt("wsUnchanged"), lines=30))
                if out.get("cursor"):
                    dlg.add(row(button(tt("more"), lambda: load({"cursor": out["cursor"]}))))
                if out.get("token") and action == "verifySuite":
                    dlg.add(labeled(tt("reason"), reason))
                if out.get("token"):
                    def decide(b):
                        if action == "verifySuite" and not reason.toPlainText().strip():
                            raise ValueError("team.required")
                        dlg.call("decide", {"token": out["token"], "reason": reason.toPlainText() or None},
                                 lambda result: (dlg.close(), reload(result)), sender=b, workspace=True)
                    dlg.add(note(tt("wsFinal"), True), row(dlg.action(ws_title(ctx, action), decide,
                                                                      primary=action != "drop", danger=action == "drop")))

            def failed(error):
                if not dlg.scroll.layout_.count():
                    dlg.close()
                    self.sheet.fail(error)
                else:
                    dlg.fail(error)
            ctx.call("/api/workspace/review", query, shown, failed, owner=dlg)
        load({"id": state["id"], "revision": state["revision"], "action": action, "paths": paths})

    def inspect(self, state: dict, item: dict, reload) -> None:
        ctx, tt = self.ctx, self.ctx.tt
        dlg = Sheet(ctx, self.sheet, tt("wsInspect"))
        other = select([("", "—")] + [(a["id"], a["snapshot"] + " · " + a["sha256"][:12]) for a in state["artifacts"]
                                      if a["id"] != item["id"]], "")
        reason = text_area("", 2)

        def render():
            def shown(result):
                token = result.pop("token", None)
                other.setParent(None)
                reason.setParent(None)
                dlg.replace(note(tt("wsArtifactHint")), labeled(tt("ws_compare"), other), json_view(result, 24))
                if token:
                    def decide(action):
                        def run(b):
                            if action != "folder" and not reason.toPlainText().strip():
                                raise ValueError("team.required")
                            dlg.call("artifact-decision", {"token": token, "action": action,
                                                           "reason": reason.toPlainText()},
                                     lambda receipt: (dlg.close(), reload(receipt)), sender=b, workspace=True)
                        return dlg.action(tt("artifact_" + action), run, primary=action == "accept")
                    dlg.add(labeled(tt("reason"), reason), line_of([decide(a) for a in ("folder", "accept", "reject")]))
            dlg.call("inspect", {"id": state["id"], "revision": state["revision"], "artifact": item["id"],
                                 "other": other.currentData()}, shown, workspace=True)
        other.currentIndexChanged.connect(lambda _i: render())
        render()

    def combine(self) -> None:
        """Merge copies: choose the inputs, review the plan and conflicts, resolve each conflict, then create."""
        ctx, tt = self.ctx, self.ctx.tt
        copies = self.catalog.get("copies") or []
        fields = box()
        rows_: list = []

        def add():
            seed = copies[len(rows_)] if len(rows_) < len(copies) else {}
            ident = text_field(seed.get("id", ""), ltr=True)
            version = text_field(seed.get("current", "V1"), ltr=True)
            rows_.append(lambda: {"id": ident.text().strip(), "version": version.text().strip()})
            fields.layout().addWidget(grid(labeled(tt("wsCopyID"), ident), labeled(tt("wsVersionLabel"), version),
                                           columns=2))
        add()
        reason = text_area("", 2)
        dlg = Sheet(ctx, self.sheet, tt("wsMerge"), note(tt("wsMergeHint")), fields, row(button(tt("wsMoreInput"), add)),
                    labeled(tt("reason"), reason))

        def preview(data, sender=None):
            def planned(plan):
                panel = Sheet(ctx, dlg, tt("wsMerge"),
                              plan.get("conflicts") and note(tt("wsConflict") + " " + ", ".join(plan["conflicts"]), True),
                              not plan.get("equivalentChecks") and note(tt("wsDifferent"), True),
                              fold(tt("wsManifest"), json_view(plan["plan"]), json_view(plan["sources"])),
                              pre(plan["page"].get("content") or tt("wsUnchanged"), lines=24))
                if plan.get("conflicts"):
                    panel.add(note(tt("wsResolveHelp"), True))
                    decisions = []
                    for path in plan["conflicts"]:
                        pick = select([("", "—")] + [(i, i + " · " + (ws_title(ctx, "delete_file") if v.get("deleted")
                                                                       else v["digest"][:12]))
                                                     for i, v in plan["choices"][path].items()], "")
                        panel.add(labeled(path, pick))
                        decisions.append((path, pick))

                    def resolved(b):
                        if any(not p.currentData() for _, p in decisions):
                            raise ValueError("wsConflict")
                        choice = {path: {"id": p.currentData(), "digest": plan["choices"][path][p.currentData()]["digest"]}
                                  for path, p in decisions}
                        panel.close()
                        preview({**data, "resolutions": choice})
                    panel.add(panel.action(tt("preview"), resolved, primary=True))
                if plan.get("cursor"):
                    panel.add(row(button(tt("more"), lambda: (preview({"cursor": plan["cursor"]}), panel.close()))))
                if plan.get("token"):
                    panel.add(panel.action(tt("wsCreate"), lambda b: panel.call(
                        "merge", {"token": plan["token"]}, lambda out: (panel.close(), dlg.close(), self.show(out["id"])),
                        sender=b, workspace=True), primary=True))
            dlg.call("merge-preview", data, planned, sender=sender, workspace=True)
        dlg.add(dlg.action(tt("preview"), lambda b: preview({"binding": self.binding, "inputs": [fn() for fn in rows_],
                                                              "reason": reason.toPlainText()}, b), primary=True))


def open_copies(ctx: Context, parent, *, chat: str | None = None, team: dict | None = None, refresh=None,
                can_create: bool = True) -> Copies:
    """The working copies of a chat (`chat` = its key) or of a Team seat (`team` = {team, run, seat})."""
    return Copies(ctx, parent, team if team else {"chat": chat}, refresh, can_create)
