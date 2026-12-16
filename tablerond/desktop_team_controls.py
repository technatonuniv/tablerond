"""Owner controls of a running team in the desktop window: batches, amendments of staff, requirements, holds and
limits, the mandate editor, owner intents with their two-step preview, skills, per-seat authority and team-wide
governance. Same routes and tokens as web/team-controls.js and team-governance.js: a form is never an approval."""
from __future__ import annotations

from PySide6.QtCore import QDateTime, QTimer
from PySide6.QtWidgets import QCheckBox, QDateTimeEdit, QLineEdit, QPlainTextEdit, QWidget

from .desktop_team_tools import (POLICY_TOOLS, Number, Sheet, box, fold, grid, json_view, labeled, line_of,
                                 lines_of, names_of, note, object_editor, parse_object, pre, select, team_call,
                                 team_card, team_cost, text_area, text_block, text_field, tick, ws_title)
from .desktop_widgets import Context, button, row


class Heartbeat:
    """Keeps an attended batch alive while its Team page is open (the page's 12 s interval)."""

    def __init__(self, ctx: Context, owner: QWidget, beat: str):
        self.ctx, self.beat = ctx, beat
        self.timer = QTimer(owner)
        self.timer.setInterval(12000)
        self.timer.timeout.connect(self.tick)
        self.timer.start()

    def tick(self):
        team_call(self.ctx, "heartbeat", {"heartbeat": self.beat},
                  lambda r: None if r.get("active") else self.timer.stop(), lambda e: self.timer.stop(),
                  owner=self.timer.parent())


def team_batch(ctx: Context, parent, state: dict, refresh) -> None:
    run = state["run"]
    count = Number(min(4, run["remaining"]) if run.get("remaining") is not None else 4)
    parallel, reserve, seconds = Number(2, 8), Number(0, 100, 0), Number(300, 3600)
    auto, managers, disconnect, optimize = tick(ctx.tt("batchAuto")), tick(ctx.tt("batchManagers")), \
        tick(ctx.tt("batchOffline")), tick(ctx.tt("optimize"))
    until = select([(k, ctx.tt(k) if k else ctx.tt("batchEnd")) for k in ("", "plan", "report", "audit")], "")
    sheet = Sheet(ctx, parent, ctx.tt("batch"), note(ctx.tt("batchHelp")),
                  grid(labeled(ctx.tt("max"), count), labeled(ctx.tt("batchParallel"), parallel),
                       labeled(ctx.tt("batchSeconds"), seconds), labeled(ctx.tt("batchReserve"), reserve),
                       labeled(ctx.tt("batchMilestone"), until), columns=2), auto, disconnect, optimize, managers)
    if run.get("mandate"):
        auto.setEnabled(bool(run["mandate"].get("automatic")))
        disconnect.setEnabled(bool((run.get("resources") or {}).get("disconnected")))
        if not auto.isEnabled():
            sheet.add(note(ctx.tt("batchManual")))
    managers.setEnabled(False)

    def auto_changed(on):
        managers.setEnabled(on and bool(run.get("mandate")))
        if not managers.isEnabled():
            managers.setChecked(False)
    auto.toggled.connect(auto_changed)

    def preview(b):
        options = {"id": state["id"], "revision": state["revision"], "calls": count.value(),
                   "parallel": parallel.value(), "seconds": seconds.value(), "reserve": reserve.value(),
                   "unattended": auto.isChecked(), "disconnect": disconnect.isChecked(), "until": until.currentData(),
                   "optimize": optimize.isChecked(), "managers": managers.isChecked()}

        def planned(plan):
            check = Sheet(ctx, sheet, ctx.tt("batch"),
                          note(ctx.tt("batchMandate" if options["unattended"] else "batchOnce"), options["unattended"]),
                          json_view(plan["options"]), plan.get("switches") and json_view(plan["switches"]),
                          [team_card(ctx, c, sheet) for c in plan["cards"].values()],
                          [box(text_block(c["seat"] + " · " + ctx.tt(c["mode"]) + " · " + team_cost(ctx, c.get("reserve"))),
                               team_card(ctx, c["card"], sheet), pre(c["prompt"], ltr=False)) for c in plan["contexts"]])

            def start(b2):
                def started(out):
                    if not options["disconnect"] and out.get("heartbeat"):
                        Heartbeat(ctx, parent, out["heartbeat"])
                    check.close()
                    sheet.close()
                    refresh()
                check.call("batch", {"token": plan["token"]}, started, sender=b2)
            check.footer(check.action(ctx.tt("batchStart"), start, primary=True))
        sheet.call("batch-preview", options, planned, sender=b)
    sheet.add(sheet.action(ctx.tt("preview"), preview, primary=True))


def team_amend(ctx: Context, parent, state: dict, catalog: dict, refresh, action: str, seat: dict | None = None) -> None:
    run = state["run"]
    reason = text_area("", 2)
    profiles = [(c["id"], c["name"] + " · " + str(c.get("model"))) for c in catalog["connections"] if c["transport"] != "cli"]
    parts = []
    if action == "staff":
        people = [s for s in run["seats"].values() if s["grade"] not in ("expert", "auditor")]
        grade = select([(k, ctx.tt(k)) for k in ([seat["grade"]] if seat else ["senior", "middle", "junior"])],
                       (seat or {}).get("grade", "junior"))
        managers = [("owner", ctx.tt("owner"))] if (seat or {}).get("id") == "S1" else \
            [(s["id"], s["id"] + " · " + ctx.tt(s["grade"])) for s in people if s["id"] != (seat or {}).get("id")]
        manager = select(managers, (seat or {}).get("parent", "S1"))
        profile = select(profiles, (seat or {}).get("profile"))
        task = text_area((seat or {}).get("task", ""), 2)
        after = text_field(", ".join((seat or {}).get("after") or []), ltr=True, placeholder="S2, S3")
        parts = [note(ctx.tt("staffHint"), True), grid(labeled(ctx.tt("roster"), grade),
                                                      labeled(ctx.tt("manager"), manager), columns=2),
                 labeled(ctx.tt("profile"), profile), labeled(ctx.tt("task"), task), labeled(ctx.tt("after"), after)]

        def prepare():
            return {"seat": (seat or {}).get("id", ""), "grade": grade.currentData(), "parent": manager.currentData(),
                    "task": task.toPlainText(), "profile": profile.currentData(), "after": names_of(after.text())}
    elif action == "requirements":
        objective = text_area(run["objective"], 3)
        exclusions = text_area(run.get("exclusions", ""), 2)
        criteria = text_area("\n".join(run["criteria"].values()), 3)
        parts = [note(ctx.tt("staffHint"), True), labeled(ctx.tt("objective"), objective),
                 labeled(ctx.tt("exclusions"), exclusions), labeled(ctx.tt("criteria"), criteria)]

        def prepare():
            return {"objective": objective.toPlainText(), "exclusions": exclusions.toPlainText(),
                    "criteria": lines_of(criteria.toPlainText())}
    elif action == "hold":
        status = text_block("")
        scope = select([(k, ctx.tt("hold_" + k)) for k in ("seat", "task", "subtree")], "subtree")

        def releasing():
            return bool((run.get("holds") or {}).get(seat["id"] + "-" + scope.currentData()))

        def show():
            status.setText(ctx.tt("release" if releasing() else "freeze"))
        scope.currentIndexChanged.connect(lambda _i: show())
        show()
        parts = [labeled(seat["id"], scope), status]

        def prepare():
            return {"seat": seat["id"], "scope": scope.currentData(), "release": releasing()}
    else:
        limits = [(k, Number((run.get("limits") or {}).get(k), 1000000, 0 if k in ("returns", "hires") else 1))
                  for k in ("seats", "hires", "depth", "reports", "returns")]
        parts = [note(ctx.tt("limitHint")), grid(*[labeled(ctx.tt("limit_" + k), f) for k, f in limits])]

        def prepare():
            return {k: f.maybe() for k, f in limits}
    sheet = Sheet(ctx, parent, ctx.tt("edit_" + action), parts, labeled(ctx.tt("reason"), reason))

    def preview(b):
        if not reason.toPlainText().strip():
            raise ValueError("team.required")
        data = {"id": state["id"], "revision": state["revision"], "action": action, "reason": reason.toPlainText(),
                **prepare()}

        def planned(plan):
            token = plan.pop("token", None)
            review = Sheet(ctx, sheet, ctx.tt("edit_" + action), json_view(plan, 24))

            def confirm(b2):
                review.call("amend", {"token": token}, lambda _r: (review.close(), sheet.close(), refresh()), sender=b2)
            review.footer(review.action(ctx.tt("amendConfirm"), confirm, primary=True))
        sheet.call("amend-preview", data, planned, sender=b)
    sheet.add(sheet.action(ctx.tt("preview"), preview, primary=True))


# --- mandate and owner intents ------------------------------------------------------------------------------------

def offer(ctx: Context, keys, chosen=None) -> QWidget:
    return select([(k, ctx.tt("policy_" + k)) for k in keys], chosen or keys[0])


class PolicyEditor:
    """The mandate: staffing, tools and their paths, capacity and caps, details as JSON, review quality. `value()`
    returns the mandate in the server's shape; `apply(data)` adds it to a launch."""

    def __init__(self, ctx: Context, profiles: list, initial: dict | None = None, with_review: bool = False):
        self.ctx = ctx
        tt = ctx.tt
        initial = initial or {}
        limits, resources = initial.get("limits") or {}, initial.get("resources") or {}
        self.mode = offer(ctx, ["supervised", "delegated", "hierarchy"], initial.get("staffing"))
        self.edit = offer(ctx, ["ask", "repeat"], initial.get("edits"))
        self.test = offer(ctx, ["disabled", "ask", "automatic"], initial.get("tests"))
        self.build = offer(ctx, ["disabled", "ask", "automatic"], initial.get("builds"))
        self.jobs = [(name, tick(ws_title(ctx, name), name in (initial.get("tools") or []))) for name in POLICY_TOOLS]
        self.providers = [(c, tick(c["id"] + " · " + c["name"] + " · " + str(c.get("model")),
                                   c["id"] in (initial.get("profiles") or [])))
                          for c in profiles if c.get("transport") != "cli"]
        self.flags = {k: tick(tt("policyFlag_" + k), initial.get(k, k == "skills"))
                      for k in ("future", "planApproval", "automatic", "optimize", "comparisons", "skills")}
        self.grades = [(g, tick(tt(g), not initial.get("grades") or g in initial["grades"]))
                       for g in ("senior", "middle", "junior")]
        self.paths = text_area("\n".join(initial.get("paths") or []), 3, ltr=True, placeholder="src/main.py\nnotes.txt")
        self.writers = text_field(", ".join(initial.get("writers") or []), ltr=True, placeholder="S1, S2")
        caps = resources.get("caps") or {}
        self.caps = [(k, Number(caps.get(k), 2 ** 53 - 1)) for k in ("calls", "tokens", "cost", "operations", "jobs")]
        self.bounds = [(k, Number(limits.get(k), 1000000, 0 if k in ("hires", "returns") else 1))
                       for k in ("seats", "hires", "depth", "reports", "returns")]
        self.deputies = Number(initial.get("deputies"), 1000000, 0)
        self.parallel = Number(resources.get("parallel"), 1000)
        self.failures = Number(resources.get("failures", 3))
        self.cycles = Number(resources.get("cycles", 3))
        self.seconds = Number(resources.get("seconds"), 31536000)
        self.until = QDateTimeEdit()
        self.until.setCalendarPopup(True)
        self.until.setMinimumDateTime(QDateTime.fromSecsSinceEpoch(0))
        self.until.setSpecialValueText("—")
        self.until.setDateTime(QDateTime.fromSecsSinceEpoch(int(resources["deadline"])) if resources.get("deadline")
                               else self.until.minimumDateTime())
        self.offline = tick(tt("batchOffline"), resources.get("disconnected"))
        self.milestone = offer(ctx, ["none", "plan", "report", "audit", "delivery"], resources.get("milestone") or None)
        self.strict = [(k, tick(tt("policy_" + k), k in (resources.get("strict") or [])))
                       for k in ("invocations", "tokens", "cost")]
        first = self.providers[0][0]["id"] if self.providers else "profile"
        self.objects = {
            "rights": object_editor(initial.get("rights"), {"S1": {"perform": ["hire"], "assign": ["edit_file"],
                                                                   "delegate": []}}),
            "instructions": object_editor(initial.get("instructions"), [{"scope": "owner", "source": "brief",
                                                                         "key": "language", "value": "en", "seat": ""}]),
            "targets": object_editor(initial.get("targets"), {"S1": ["C1"]}),
            "efforts": object_editor(initial.get("efforts"), {first: "medium"}),
            "fallbacks": object_editor(initial.get("fallbacks"), {"S2": [first]}),
            "branches": object_editor(resources.get("branches"), {"S2": {"calls": 4}}),
            "reserves": object_editor(resources.get("reserves"), {"review": {"calls": 2}}),
        }
        self.review_flags = [(k, tick(tt("policy_" + k), k in ("blind", "organizational")))
                             for k in ("blind", "organizational", "different_model", "different_provider",
                                       "distinct_models", "distinct_providers")]
        self.types = [(k, tick(tt("policy_" + k))) for k in ("code", "architecture", "report")]
        self.only = [(k, tick(tt("policy_" + k))) for k in ("code", "architecture", "report")]
        self.difficulty = offer(ctx, ["unknown", "low", "medium", "high"])
        overrides = text_block("")
        advanced = fold(tt("policyAdvanced"),
                        note(tt("policyPermissionHint")), grid(*self.flags.values()),
                        fold(tt("policyPool"), note(tt("policyPoolHint")), [b for _, b in self.grades],
                             [b for _, b in self.providers]),
                        fold(tt("wsTools"), note(tt("wsScope")), labeled(tt("wsRead"), self.paths),
                             labeled(tt("policyWriters"), self.writers), grid(*[b for _, b in self.jobs]),
                             grid(labeled(tt("policyEdits"), self.edit), labeled(tt("ws_run_tests"), self.test),
                                  labeled(tt("ws_build"), self.build))),
                        fold(tt("policyCapacity"), note(tt("limitHint")),
                             grid(*[labeled(tt("limit_" + k), f) for k, f in self.bounds[1:]],
                                  labeled(tt("policyDeputies"), self.deputies),
                                  labeled(tt("batchParallel"), self.parallel)),
                             grid(labeled(tt("policyTime"), self.seconds), labeled(tt("policyDeadline"), self.until),
                                  labeled(tt("batchMilestone"), self.milestone)),
                             grid(labeled(tt("policyFailures"), self.failures), labeled(tt("policyCycles"), self.cycles)),
                             self.offline, note(tt("policyCapHint")),
                             grid(*[labeled(tt("policy_" + k), f) for k, f in self.caps]),
                             fold(tt("policyStrict"), note(tt("teamStrict")), [b for _, b in self.strict])),
                        fold(tt("policyDetails"), note(tt("policyJsonHint")),
                             [labeled(tt("policy_" + k), f) for k, f in self.objects.items()]),
                        with_review and fold(tt("policyQuality"), labeled(tt("policyDifficulty"), self.difficulty),
                                             note(tt("policyCategories")), line_of([b for _, b in self.types]),
                                             note(tt("policyOnly")), line_of([b for _, b in self.only]),
                                             [b for _, b in self.review_flags]))
        mark = lambda *_: overrides.setText(tt("policy_custom"))  # noqa: E731
        for child in advanced.body.findChildren(QWidget):
            signal = next((name for kind, name in ((QCheckBox, "toggled"), (QLineEdit, "textEdited"),
                                                    (QPlainTextEdit, "textChanged"), (QDateTimeEdit, "dateTimeChanged"))
                           if isinstance(child, kind)), "currentIndexChanged" if child.inherits("QComboBox") else None)
            if signal:
                getattr(child, signal).connect(mark)
        explain = text_block("")
        self.mode.currentIndexChanged.connect(lambda _i: explain.setText(tt("policyHelp_" + self.mode.currentData())))
        explain.setText(tt("policyHelp_" + self.mode.currentData()))
        self.preset = offer(ctx, ["custom", "short", "balanced", "extended"], "custom")
        self.preset.currentIndexChanged.connect(lambda _i: self._preset())
        for field in (self.caps[0][1], self.parallel, self.seconds):
            field.textEdited.connect(lambda _t: self._set_preset("custom"))
        self.box = box(grid(labeled(tt("policyStaffing"), self.mode), labeled(tt("limit_seats"), self.bounds[0][1]),
                            labeled(tt("resourcePreset"), self.preset)), explain, overrides, advanced)

    def _set_preset(self, value: str) -> None:
        self.preset.blockSignals(True)
        self.preset.setCurrentIndex(self.preset.findData(value))
        self.preset.blockSignals(False)

    def _preset(self) -> None:
        templates = {"short": [4, 1, 300], "balanced": [12, 2, 900], "extended": [40, 4, 3600]}
        target = self.preset.currentData()
        if target not in templates:
            return
        self._set_preset("custom")
        fields = [(self.ctx.tt("policy_calls"), self.caps[0][1]), (self.ctx.tt("batchParallel"), self.parallel),
                  (self.ctx.tt("policyTime"), self.seconds)]
        sheet = Sheet(self.ctx, self.box.window(), self.ctx.tt("resourcePreset"),
                      [text_block(name + " · " + (field.text() or "∞") + " → " + str(templates[target][i]))
                       for i, (name, field) in enumerate(fields)], width=420, height=260)

        def apply(_b):
            for i, (_name, field) in enumerate(fields):
                field.setText(str(templates[target][i]))
            self._set_preset(target)
            sheet.close()
        sheet.add(sheet.action(self.ctx.tt("amendConfirm"), apply, primary=True))

    def value(self) -> dict:
        def checked(rows):
            return [k for k, b in rows if b.isChecked()]
        until = self.until.dateTime()
        return {
            "staffing": self.mode.currentData(), "edits": self.edit.currentData(), "tests": self.test.currentData(),
            "builds": self.build.currentData(), "paths": lines_of(self.paths.toPlainText()),
            "writers": names_of(self.writers.text()), "profiles": [c["id"] for c, b in self.providers if b.isChecked()],
            "grades": checked(self.grades), "tools": checked(self.jobs),
            "limits": {k: f.maybe() for k, f in self.bounds}, "deputies": self.deputies.maybe(),
            **{k: b.isChecked() for k, b in self.flags.items()},
            "rights": parse_object(self.objects["rights"]), "instructions": parse_object(self.objects["instructions"], []),
            "targets": parse_object(self.objects["targets"]), "efforts": parse_object(self.objects["efforts"]),
            "fallbacks": parse_object(self.objects["fallbacks"]),
            "resources": {"seconds": self.seconds.maybe(), "parallel": self.parallel.maybe(),
                          "failures": self.failures.maybe(), "cycles": self.cycles.maybe(),
                          "caps": {k: f.maybe() for k, f in self.caps},
                          "deadline": None if until == self.until.minimumDateTime() else until.toSecsSinceEpoch(),
                          "disconnected": self.offline.isChecked(),
                          "milestone": "" if self.milestone.currentData() == "none" else self.milestone.currentData(),
                          "branches": parse_object(self.objects["branches"]),
                          "reserves": parse_object(self.objects["reserves"]), "strict": checked(self.strict)},
        }

    def apply(self, data: dict) -> None:
        data["mandate"] = self.value()
        data["brief"]["categories"] = [k for k, b in self.types if b.isChecked()]
        data["brief"]["difficulty"] = self.difficulty.currentData()
        if data["brief"]["review"]["level"]:
            data["brief"]["review"].update({k: b.isChecked() for k, b in self.review_flags},
                                           categories=[k for k, b in self.only if b.isChecked()])


def owner_intent(ctx: Context, parent, state: dict, refresh, title: str, action: str, params, controls=()) -> None:
    """Every owner decision about a running team: the reason, the server's exact preview, then the confirmation."""
    reason = text_area("", 2)
    sheet = Sheet(ctx, parent, title, list(controls), labeled(ctx.tt("reason"), reason))

    def preview(b):
        if not reason.toPlainText().strip():
            raise ValueError("team.required")
        data = {"id": state["id"], "revision": state["revision"], "run": state["run"]["id"],
                "reason": reason.toPlainText(), "action": action, **params()}

        def planned(plan):
            token = plan.pop("token", None)
            review = Sheet(ctx, sheet, title, note(ctx.tt("policyCheck")), json_view(data), json_view(plan, 24))
            review.footer(review.action(ctx.tt("amendConfirm"), lambda b2: review.call(
                "intent", {"token": token}, lambda _r: (review.close(), sheet.close(), refresh()), sender=b2),
                primary=True))
        sheet.call("intent-preview", data, planned, sender=b)
    sheet.add(sheet.action(ctx.tt("preview"), preview, primary=True))


def skill_editor(ctx: Context, parent, state: dict, refresh) -> None:
    tt = ctx.tt
    name, purpose = text_field(limit=80), text_field(limit=400)
    instructions = text_area("", 4)
    bindings = object_editor({}, {"language": "en"})
    tools = [(k, tick(ws_title(ctx, k))) for k in POLICY_TOOLS]
    inputs = [(s["name"], tick(s["name"])) for s in state["run"].get("sources") or []]

    def checked(rows):
        return [k for k, b in rows if b.isChecked()]
    owner_intent(ctx, parent, state, refresh, tt("newSkill"), "skill",
                 lambda: {"value": {"name": name.text(), "purpose": purpose.text(),
                                    "instructions": instructions.toPlainText(), "bindings": parse_object(bindings),
                                    "tools": checked(tools), "inputs": checked(inputs)}},
                 [note(tt("skillHelp")), labeled(tt("skillName"), name), labeled(tt("skillPurpose"), purpose),
                  labeled(tt("policy_instructions"), instructions), labeled(tt("skillBindings"), bindings),
                  fold(tt("wsTools"), [b for _, b in tools]), fold(tt("inputs"), [b for _, b in inputs])])


def seat_intents(ctx: Context, parent, state: dict, seat: dict, refresh, preview_turn) -> QWidget:
    """The owner's authority over one seat: contact it, pin a skill, hold a tool, a temporary grant, retire it."""
    tt = ctx.tt
    key, run = seat["id"], state["run"]

    def contact():
        intent = offer(ctx, ["question", "suggestion", "direction", "manage"])
        question = text_area("", 3)
        sheet = Sheet(ctx, parent, key + " · " + tt("contact"), labeled(tt("intent"), intent),
                      labeled(tt("question"), question), note(tt("intentHelp")), width=520, height=380)

        def go(_b):
            text = question.toPlainText()
            if not text.strip():
                raise ValueError("team.required")
            sheet.close()
            if intent.currentData() in ("manage", "question"):
                preview_turn(key, intent.currentData(), text)
            else:
                owner_intent(ctx, parent, state, refresh, tt("policy_" + intent.currentData()), intent.currentData(),
                             lambda: {"seat": key, "text": text})
        sheet.add(sheet.action(tt("preview"), go, primary=True))
    parts = [text_block(tt("task") + " · " + str(seat.get("assignment") or seat.get("task") or "")),
             fold(tt("effective"), json_view((state.get("effective") or {}).get(key)),
                  json_view((run.get("grants") or {}).get(key) or {})),
             row(button(tt("contact"), contact))]
    for ident, skill in (run.get("library") or {}).items():
        if not skill.get("revoked"):
            parts.append(row(button(tt("pinSkill") + " · " + ident, lambda s=skill: owner_intent(
                ctx, parent, state, refresh, tt("pinSkill"), "pin",
                lambda: {"seat": key, "name": s["name"], "version": s["version"]}, [json_view(s)]))))
    if seat["grade"] not in ("expert", "auditor"):
        def hold():
            tool = select([("", tt("allTools"))] + [(k, ws_title(ctx, k)) for k in POLICY_TOOLS], "")
            path = text_field(ltr=True, placeholder="src/main.py")
            owner_intent(ctx, parent, state, refresh, tt("holdTool"), "holdTool",
                         lambda: {"seat": key, "tool": tool.currentData(), "path": path.text().strip()},
                         [labeled(tt("wsTools"), tool), labeled(tt("wsPath"), path)])
        buttons = [button(tt("holdTool"), hold)]
        if run.get("mandate"):
            def temporary():
                operation = select([(k, ws_title(ctx, k)) for k in POLICY_TOOLS], "read_file")
                path = text_field(ltr=True, placeholder="src/main.py")
                uses, seconds = Number(1), Number(300, 86400)
                owner_intent(ctx, parent, state, refresh, tt("temporary"), "allow",
                             lambda: {"value": {"seat": key, "tool": operation.currentData(), "path": path.text().strip(),
                                                "uses": uses.value(), "seconds": seconds.value()}},
                             [labeled(tt("wsTools"), operation), labeled(tt("wsPath"), path),
                              grid(labeled(tt("policy_operations"), uses), labeled(tt("batchSeconds"), seconds))])
            buttons.append(button(tt("temporary"), temporary))
        if key != "S1" and run.get("mandate"):
            def retire():
                manager = text_field(seat["parent"], ltr=True, placeholder="S1")
                owner_intent(ctx, parent, state, refresh, tt("retire"), "retire",
                             lambda: {"seat": key, "parent": manager.text().strip()},
                             [labeled(tt("manager"), manager)])
            buttons.append(button(tt("retire"), retire, danger=True))
            for profile in (run["mandate"].get("fallbacks") or {}).get(key) or []:
                buttons.append(button(tt("fallback") + " · " + profile, lambda p=profile: owner_intent(
                    ctx, parent, state, refresh, tt("fallback"), "fallback", lambda: {"seat": key, "profile": p})))
        parts.append(line_of(buttons))
    return fold(tt("authority") + " · " + key, parts)


def governance(ctx: Context, parent, state: dict, catalog: dict, refresh) -> QWidget:
    """Team-wide authority: the mandate, skills, budget moves, the review rule and every pending owner decision."""
    tt = ctx.tt
    run = state["run"]

    def intent(name, action, params=lambda: {}, controls=()):
        return button(tt(name), lambda: owner_intent(ctx, parent, state, refresh, tt(name), action, params, controls))

    def mandate():
        editor = PolicyEditor(ctx, catalog["connections"], run.get("mandate") or {})
        owner_intent(ctx, parent, state, refresh, tt("mandate"), "policy", lambda: {"value": editor.value()},
                     [editor.box])

    def budget():
        source, target = text_field(ltr=True, placeholder="S2"), text_field(ltr=True, placeholder="S3")
        metric = offer(ctx, ["calls", "tokens", "cost", "operations", "jobs"])
        amount = Number(1, 2 ** 53 - 1)
        owner_intent(ctx, parent, state, refresh, tt("moveBudget"), "reallocate",
                     lambda: {"seat": source.text(), "destination": target.text(), "metric": metric.currentData(),
                              "amount": amount.value()},
                     [grid(labeled(tt("fromSeat"), source), labeled(tt("toSeat"), target),
                           labeled(tt("policyCapacity"), metric), labeled(tt("amount"), amount), columns=2)])
    review = object_editor(run.get("review"), {})
    parts = [line_of(button(tt("mandate"), mandate), button(tt("newSkill"), lambda: skill_editor(ctx, parent, state,
                                                                                                 refresh)),
                     run.get("resources") and button(tt("moveBudget"), budget),
                     intent("changeReview", "changeReview", lambda: {"value": parse_object(review)},
                            [labeled(tt("review"), review)]))]
    if state.get("reusable"):
        parts.append(fold(tt("reuseSkill"), [button(item["key"] + " · " + item["purpose"], lambda i=item: owner_intent(
            ctx, parent, state, refresh, tt("reuseSkill"), "reuseSkill", lambda: {"source": i["run"], "key": i["key"]}))
            for item in state["reusable"]]))
    if run.get("mandate"):
        parts.append(fold(tt("policyCurrent"), json_view(run["mandate"]), json_view(run.get("resources")),
                          json_view(state.get("resources"))))
    if run.get("plan") and (run.get("mandate") or {}).get("planApproval") and not run.get("planConfirmed"):
        parts.append(row(intent("approvePlan", "approvePlan", controls=[text_block(run["plan"])])))
    for key, item in (run.get("receipts") or {}).items():
        if item["outcome"]["status"] == "needsOwner":
            parts += [note(item["actor"] + " · " + item["request"]["action"], True), json_view(item["request"]),
                      line_of(intent("approve", "decision", lambda k=key: {"key": k, "allow": True}),
                              intent("refuse", "decision", lambda k=key: {"key": k, "allow": False}))]
    for name, item in (run.get("library") or {}).items():
        if not item.get("revoked"):
            parts.append(fold(name, json_view(item), row(intent("revoke", "revokeSkill", lambda n=name: {"key": n}))))
    for e in run.get("exceptions") or []:
        if not e.get("revoked"):
            parts.append(line_of(text_block(e["seat"] + " · " + ws_title(ctx, e["tool"]) + " × " + str(e["remaining"])),
                                 intent("revoke", "revoke", lambda i=e["id"]: {"key": i})))
    for key, issuer in (run.get("holdOwners") or {}).items():
        if (run.get("holds") or {}).get(key):
            parts.append(line_of(text_block(tt("frozen") + " · " + ", ".join(run["holds"][key])),
                                 intent("release", "releaseManagerHold", lambda k=key: {"key": k}, [json_view(issuer)])))
    for key, x in (run.get("toolHolds") or {}).items():
        parts.append(line_of(text_block(x["seat"] + " · " + (x.get("tool") or "") + " " + x.get("path", "")),
                             intent("release", "releaseTool", lambda k=key: {"key": k})))
    for seat, signal in (run.get("signals") or {}).items():
        parts += [note(seat + " · " + tt(signal["reason"]), True), fold(tt("why"), json_view(signal)),
                  row(intent("acknowledge", "acknowledge", lambda s=seat: {"seat": s}))]
    for x in run.get("messages") or []:
        if x.get("active"):
            parts.append(line_of(text_block(x["seat"] + " · " + x["text"]),
                                 intent("revoke", "retract", lambda i=x["id"]: {"key": i})))
    for key, candidate in (run.get("candidatesByCopy") or {}).items():
        target = text_field(ltr=True, placeholder="S1")
        released = key in (run.get("releasedCopies") or [])
        parts.append(fold(candidate["seat"] + " · " + candidate["snapshot"] + " · " + key, json_view(candidate),
                          line_of(intent("chooseCandidate", "approveWork", lambda k=key: {"key": k}),
                                  released and intent("takeover", "takeover",
                                                      lambda k=key, t=target: {"key": k, "seat": t.text().strip()},
                                                      [labeled(tt("toSeat"), target)]))))
    if run.get("selection"):
        parts.append(text_block(tt("selected") + " · " + run["selection"]["key"] + " · " +
                                str(run["selection"].get("reason", ""))))
    return box(parts)


