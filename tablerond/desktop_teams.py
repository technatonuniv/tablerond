"""Teams in the desktop window: the list of teams in the navigator, the overview with connections, the launch form
(roster, brief, mandate, review) and each team's page — controls, seats in their reporting tree, meetings,
agreements, the delivery report and history. Same routes, revisions and exact previews as web/teams.js; the owner
dialogs live in desktop_team_tools and the working copies in desktop_copies. In demo mode the simulation of a
sample assignment runs in memory, as the page's openTeamDemo()."""
from __future__ import annotations

import json

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QMenu, QToolButton, QVBoxLayout, QWidget

from .config import CFG
from .desktop_copies import open_copies
from .desktop_participants import open_updates
from .desktop_team_controls import PolicyEditor, governance, owner_intent, seat_intents, team_amend, team_batch
from .desktop_team_records import team_archives, team_memory
from .desktop_team_tools import (GRADES, Number, Sheet, box, fold, forecast_view, grid, inbox_button, json_view,
                                 labeled, line_of, lines_of, note, pre, save_report, seat_status, select, source_fold,
                                 stats, team_call, team_card, team_cost, team_error, team_insights, team_observer,
                                 text_area, text_block, text_field, tick, when_text)
from .desktop_widgets import (Context, Document, Scroll, Section, button, card, closed_arrow, column, combo, confirm,
                              copy_text,
                              has_focus_inside, heading, label, row)


COLLAPSED: set[str] = set()


class TeamsSection(Section):
    key = "teams"
    icon_name = "team"

    def __init__(self, ctx: Context):
        super().__init__(ctx)
        self.nav: TeamsNavigator | None = None
        self.catalog: dict | None = None

    def title(self) -> str:
        return self.ctx.tt("teams")

    def navigator(self) -> QWidget:
        self.nav = TeamsNavigator(self)
        return self.nav

    def welcome_actions(self) -> list:
        return [(self.ctx.tt("teams"), "team", self.open_home)]

    def open_home(self) -> "TeamsHome":
        doc = self.ctx.find("teams:home") or TeamsHome(self)
        self.ctx.open(doc)
        return doc

    def open_team(self, ident: str, run: str = "") -> "TeamDoc":
        doc = self.ctx.find("team:" + ident)
        if doc is None:
            doc = TeamDoc(self, ident, run)
        elif run and run != doc.run:
            doc.run = run
            doc.refresh()
        self.ctx.open(doc)
        return doc

    def create(self, prior: dict | None = None, reuse: bool = False) -> None:
        """The launch form. With `prior` it starts from a team (template or repeat) or an archived template."""
        def ready(catalog):
            key = "teams:new" + (":" + prior["id"] if prior and prior.get("id") and not prior.get("imported") else "")
            old = self.ctx.find(key)
            if old is not None and self.ctx.window:
                self.ctx.window.documents.close(old)
            self.ctx.open(TeamSetup(self, key, catalog, prior, reuse))
        team_call(self.ctx, "catalog", {}, ready, get=True)

    def refresh(self) -> None:
        if self.nav:
            self.nav.refresh()
        home = self.ctx.find("teams:home")
        if home is not None:
            home.refresh()

    def restore(self, key: str):
        if key == "teams:home":
            return TeamsHome(self)
        if key.startswith("team:") and len(key) > 5:
            return TeamDoc(self, key[5:])
        return None  # an unfinished launch form is not restored: it held no approval

    def menu_actions(self) -> list:
        from PySide6.QtGui import QAction
        ctx = self.ctx
        items = [(ctx.tt("create"), lambda: self.create()),
                 (ctx.tt("archiveTitle"), lambda: team_archives(ctx, ctx.window, None, self.from_archive))]
        if CFG.get("demo"):  # the menu is built before the first metadata arrives
            items.append((ctx.text.demo("title"), lambda: team_demo(ctx, ctx.window)))
        actions = []
        for text, handler in items:
            action = QAction(text, ctx.window)
            action.triggered.connect(handler)
            actions.append(action)
        return actions

    def from_archive(self, draft: dict) -> None:
        self.create({**draft, "imported": True})


# --- navigator and overview -----------------------------------------------------------------------------------------

class TeamsNavigator(QWidget):
    def __init__(self, section: TeamsSection):
        super().__init__()
        self.section = section
        ctx = self.ctx = section.ctx
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(button(ctx.tt("create"), section.create, icon_name="plus", primary=True))
        layout.addWidget(button(ctx.tt("teams"), section.open_home, icon_name="team"))
        self.demo = button(ctx.text.demo("title"), lambda: team_demo(ctx, ctx.window), icon_name="branch")
        layout.addWidget(self.demo)
        self.meta_changed()
        ctx.meta_changed.connect(self.meta_changed)  # the navigator is built before the first metadata arrives
        self.list = QListWidget()
        self.list.itemActivated.connect(self.opened)
        self.list.itemClicked.connect(self.opened)
        layout.addWidget(self.list, 1)
        layout.addWidget(button(ctx.tt("archiveTitle"), lambda: team_archives(ctx, ctx.window, None,
                                                                               section.from_archive)))
        self.timer = QTimer(self)
        self.timer.setInterval(15000)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.refresh()

    def meta_changed(self, *_args) -> None:
        self.demo.setVisible(bool(self.ctx.meta.get("demo")))

    def opened(self, item: QListWidgetItem) -> None:
        ident = item.data(Qt.ItemDataRole.UserRole)
        if ident:
            self.section.open_team(ident)

    def showEvent(self, event):  # noqa: N802 (Qt name)
        super().showEvent(event)
        self.refresh()

    def refresh(self) -> None:
        if not self.isVisible() and self.list.count():
            return
        team_call(self.ctx, "catalog", {}, self.show_catalog, lambda e: None, owner=self, get=True)

    def show_catalog(self, catalog: dict) -> None:
        self.section.catalog = catalog
        current = self.list.currentItem().data(Qt.ItemDataRole.UserRole) if self.list.currentItem() else None
        self.list.clear()
        for entry in catalog["teams"]:
            damaged = entry.get("status") == "damaged"
            item = QListWidgetItem(self.ctx.tt("damaged") if damaged else
                                   entry["name"] + " · " + self.ctx.tt(entry["status"]))
            item.setToolTip(self.ctx.tt("runs") + " · " + str(entry.get("count", "")))
            if not damaged:
                item.setData(Qt.ItemDataRole.UserRole, entry["id"])
            self.list.addItem(item)
            if entry.get("id") == current:
                self.list.setCurrentItem(item)
        if not catalog["teams"]:
            item = QListWidgetItem(self.ctx.tt("blank"))
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(item)


class TeamsHome(Document):
    def __init__(self, section: TeamsSection):
        super().__init__(section.ctx, "teams:home")
        self.section = section
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.scroll = Scroll(self, margins=16)
        layout.addWidget(self.scroll)
        self.refresh()

    def title(self) -> str:
        return self.ctx.tt("teams")

    def icon_name(self) -> str:
        return "team"

    def refresh(self) -> None:
        team_call(self.ctx, "catalog", {}, self.render, owner=self, get=True)

    def render(self, catalog: dict) -> None:
        ctx, tt = self.ctx, self.ctx.tt
        s = self.scroll
        s.clear()
        s.add(line_of(heading(tt("mode")), button(tt("create"), self.section.create, primary=True),
                      ctx.meta.get("demo") and button(ctx.text.demo("title"), lambda: team_demo(ctx, self)),
                      button(tt("archiveTitle"), lambda: team_archives(ctx, self, None, self.section.from_archive))))
        s.add(text_block(tt("lead")))
        s.add(note(tt("demo") if catalog.get("demo") else tt("caution")))
        if not catalog["teams"]:
            s.add(label(tt("blank"), muted=True))
        for entry in catalog["teams"]:
            if entry.get("status") == "damaged":
                s.add(note(tt("damaged"), True))
                continue
            status = label(tt(entry["status"]), wrap=False)
            status.setProperty("badge", True)
            s.add(card(line_of(label(entry["name"], bold=True), status, label(tt("runs") + " · " + str(entry["count"]),
                                                                              muted=True),
                               "stretch", button(ctx.dt("open"), lambda e=entry: self.section.open_team(e["id"])))))
        s.add(fold(tt("connections"), [team_card(ctx, c, self) for c in catalog["connections"]],
                   row(button(tt("updates"), lambda: open_updates(ctx, self)))))
        s.finish()


# --- the launch form -------------------------------------------------------------------------------------------------

class Roster(QWidget):
    """The seats of a new team: grade, manager, profile, specialty and task; the first seat is the architect."""

    def __init__(self, ctx: Context, members: list, profiles: list, fixed: bool):
        super().__init__()
        self.ctx, self.members, self.profiles, self.fixed = ctx, members, profiles, fixed
        self.setLayout(QVBoxLayout())
        self.layout().setContentsMargins(0, 0, 0, 0)
        self.draw()

    def draw(self) -> None:
        ctx, tt = self.ctx, self.ctx.tt
        layout = self.layout()
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        members = self.members
        for index, seat in enumerate(members):
            ident = "S" + str(index + 1)
            if seat["grade"] in ("architect", "auditor"):
                parents = [("owner", tt("owner"))]
            else:
                parents = []
                for i, p in enumerate(members[:index]):
                    can = p["grade"] == "auditor" if seat["grade"] == "expert" else \
                        p["grade"] in GRADES and seat["grade"] in GRADES and GRADES.index(p["grade"]) < GRADES.index(seat["grade"])
                    if can:
                        parents.append(("S" + str(i + 1), "S" + str(i + 1) + " · " + tt(p["grade"])))
            if seat.get("parent") not in [k for k, _ in parents]:
                seat["parent"] = parents[0][0] if parents else ""
            grades = (GRADES[1:] + ["auditor", "expert"]) if index else ["architect"]
            grade = select([(g, tt(g)) for g in grades], seat["grade"])
            parent = select(parents, seat["parent"])
            options = [(p["id"], p["name"] + " · " + str(p.get("model"))) for p in self.profiles]
            if not seat.get("profile"):
                options.insert(0, ("", tt("chooseProfile")))
            elif not any(p["id"] == seat["profile"] for p in self.profiles):
                options.insert(0, (seat["profile"], tt("unavailable")))
            profile = select(options, seat.get("profile") or "")
            seat["profile"] = profile.currentData()
            grade.setEnabled(not self.fixed and index > 0)
            parent.setEnabled(not self.fixed and len(parents) > 1)
            profile.setEnabled(not self.fixed)
            grade.currentIndexChanged.connect(lambda _i, s=seat, g=grade: (s.update(grade=g.currentData()), self.later()))
            profile.currentIndexChanged.connect(lambda _i, s=seat, p=profile: s.update(profile=p.currentData()))
            parent.currentIndexChanged.connect(lambda _i, s=seat, p=parent: s.update(parent=p.currentData()))
            specialty = text_field(seat.get("specialty", ""), limit=120)
            specialty.setEnabled(not self.fixed)
            specialty.textEdited.connect(lambda t, s=seat: s.update(specialty=t))
            task = text_field(seat.get("task", ""), limit=2000)
            task.textEdited.connect(lambda t, s=seat: s.update(task=t))
            remove = None
            if not self.fixed and index > 0:
                remove = button("", lambda i=index: self.remove(i), icon_name="trash",
                                tip=tt("removeSeat") + " " + ident)
            badge = label(ident, bold=True, wrap=False)
            badge.setProperty("badge", True)
            layout.addWidget(card(line_of(badge, label(tt(seat["grade"]), bold=True), "stretch", remove),
                                  grid(labeled(tt("grade"), grade), labeled(tt("parent"), parent),
                                       labeled(tt("profile"), profile)),
                                  grid(labeled(tt("specialty"), specialty), labeled(tt("task"), task), columns=2)))
        if not self.fixed:
            layout.addWidget(row(button(tt("add"), self.add, icon_name="plus")))

    def later(self) -> None:
        QTimer.singleShot(0, self.draw)  # never delete the combo box whose signal is running

    def add(self) -> None:
        self.members.append({"grade": "senior", "parent": "S1", "profile": self.profiles[0]["id"] if self.profiles
                             else "", "specialty": ""})
        self.draw()

    def remove(self, index: int) -> None:
        ident = "S" + str(index + 1)
        del self.members[index]
        for other in self.members:
            if other.get("parent") == ident:
                other["parent"] = ""
            elif other.get("parent", "").startswith("S") and int(other["parent"][1:]) > index + 1:
                other["parent"] = "S" + str(int(other["parent"][1:]) - 1)
        self.later()


class DiscussionInputs(QWidget):
    """Decisions and materials of one of the project's chats that the brief may include."""

    def __init__(self, ctx: Context):
        super().__init__()
        self.ctx = ctx
        self.project, self.chat, self.selected, self.revision = "", "", {}, 0
        self.setLayout(QVBoxLayout())
        self.layout().setContentsMargins(0, 0, 0, 0)

    def clear(self) -> None:
        layout = self.layout()
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def reset(self, project: str, chats: list) -> None:
        self.revision += 1
        self.project, self.chat, self.selected = project, "", {}
        self.clear()
        if not chats:
            return
        choose = select([("", self.ctx.tt("none"))] + [(c["key"], c["title"]) for c in chats], "")
        self.items = column(spacing=4)
        choose.currentIndexChanged.connect(lambda _i: self.pick(choose.currentData()))
        self.layout().addWidget(labeled(self.ctx.tt("inputs"), choose))
        self.layout().addWidget(self.items)

    def pick(self, chat: str) -> None:
        self.revision += 1
        self.chat, self.selected = chat, {}
        layout = self.items.layout()
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if chat:
            self.load(0)

    def load(self, offset: int) -> None:
        seq = self.revision
        tt = self.ctx.tt

        def shown(page):
            if seq != self.revision:
                return
            layout = self.items.layout()
            if not offset:
                layout.addWidget(note(tt("inputHint" if page["items"] else "noInputs")))
            for item in page["items"]:
                box_ = tick(tt(item["kind"]) + " · " + item["label"])
                box_.toggled.connect(lambda on, i=item: self.selected.update({i["key"]: i["version"]}) if on
                                     else self.selected.pop(i["key"], None))
                layout.addWidget(box_)
            if page.get("next") is not None:
                more = button(tt("more"))
                more.clicked.connect(lambda _=False: (more.deleteLater(), self.load(page["next"])))
                layout.addWidget(more)

        def failed(error):
            if seq == self.revision:
                self.items.layout().addWidget(note(team_error(self.ctx, error), True))
        team_call(self.ctx, "inputs", {"project": self.project, "chat": self.chat, "offset": offset}, shown, failed,
                  owner=self, get=True)

    def value(self):
        return {"chat": self.chat, "items": dict(self.selected)} if self.selected else None


class TeamSetup(Document):
    def __init__(self, section: TeamsSection, key: str, catalog: dict, prior: dict | None, reuse: bool):
        super().__init__(section.ctx, key)
        self.section, self.catalog, self.prior, self.reuse = section, catalog, prior, reuse
        ctx, tt = self.ctx, self.ctx.tt
        self.profiles = [p for p in catalog["connections"] if p["transport"] != "cli"]
        self.members = [dict(s) for s in prior["roster"]] if prior and prior.get("roster") else \
            [{"grade": "architect", "parent": "owner", "profile": self.profiles[0]["id"] if self.profiles else "",
              "specialty": ""}]
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.scroll = Scroll(self, margins=16)
        layout.addWidget(self.scroll)
        self.name = text_field(prior["name"] if reuse or (prior and prior.get("imported")) else "", limit=80)
        self.name.setEnabled(not reuse)
        self.project = select([("", tt("textOnly"))], "")
        self.projects: list = []
        self.objective = text_area("", 3)
        self.exclusions = text_field(limit=4000)
        self.criteria = text_area("", 2)
        self.files = text_area("", 2, ltr=True)
        self.inputs = DiscussionInputs(ctx)
        self.file_box = column(labeled(tt("files"), self.files), label(tt("fileHint"), muted=True), self.inputs)
        self.file_box.hide()
        self.project.currentIndexChanged.connect(lambda _i: self.project_changed())
        if prior and prior.get("imported"):
            self.objective.setPlainText(prior.get("objective", ""))
            self.exclusions.setText(prior.get("exclusions", ""))
            self.criteria.setPlainText("\n".join(prior.get("criteria") or []))
        review = ((prior or {}).get("run") or {}).get("review") or {}
        self.policy = PolicyEditor(ctx, self.profiles, {}, True)
        self.level = select([(str(n), tt("level" + str(n)) if n else tt("optional")) for n in range(5)],
                            str(review.get("level") or 0))
        self.rule = select([(k, tt(k)) for k in ("majority", "unanimous", "fixed", "arbitration")],
                           review.get("rule") or "majority")
        self.threshold = Number(review.get("threshold") or 1, 1000)
        self.threshold_box = labeled(tt("threshold"), self.threshold)
        self.review_hint = label(tt("panelHint"), muted=True)
        self.level.currentIndexChanged.connect(lambda _i: self.adjust())
        self.rule.currentIndexChanged.connect(lambda _i: self.adjust())
        self.allowance = Number(catalog.get("allowance"), 1000000)
        self.unlimited = tick(tt("unlimited"))
        self.unlimited.toggled.connect(lambda on: self.allowance.setEnabled(not on))
        self.seats = Roster(ctx, self.members, self.profiles, reuse)
        self.missing = note(tt("noApi"), True)
        self.missing.setVisible(not self.profiles)
        self.issue = label("")
        self.issue.setStyleSheet("color: #c62828")
        self.send = button(tt("preflight"), self.preflight, primary=True)
        self.send.setEnabled(bool(self.profiles))
        s = self.scroll
        s.add(heading(tt("repeat" if reuse else "template" if prior else "create")))
        s.add(note(tt("templateHint") if prior else tt("caution")))
        s.add(grid(labeled(tt("name"), self.name), labeled(tt("project"), self.project), columns=2))
        s.add(labeled(tt("objective"), self.objective))
        s.add(labeled(tt("criteria"), self.criteria))
        s.add(fold(tt("advanced"), labeled(tt("exclusions"), self.exclusions), self.file_box))
        s.add(line_of(heading(tt("roster"), 2), button(tt("reloadProfiles"), self.reload_profiles)))
        s.add(self.seats)
        s.add(self.missing)
        s.add(self.policy.box)
        s.add(grid(labeled(tt("review"), self.level), labeled(tt("rule"), self.rule), self.threshold_box))
        s.add(self.review_hint)
        s.add(line_of(labeled(tt("max"), self.allowance), self.unlimited))
        s.add(self.issue)
        s.add(line_of(self.send, button(ctx.t("cancel"), self.cancel)))
        s.finish()
        self.adjust()
        ctx.call("/api/tree", {}, self.got_tree, lambda e: None, owner=self, method="GET")
        QTimer.singleShot(0, (self.objective if reuse else self.name).setFocus)

    def title(self) -> str:
        return self.ctx.tt("repeat" if self.reuse else "template" if self.prior else "create")

    def icon_name(self) -> str:
        return "team"

    def got_tree(self, tree: dict) -> None:
        self.projects = tree.get("projects") or []
        for p in self.projects:
            self.project.addItem(p["name"], p["id"])

    def project_changed(self) -> None:
        pid = self.project.currentData()
        self.file_box.setVisible(bool(pid))
        self.files.clear()
        chats = next((p.get("chats") or [] for p in self.projects if p["id"] == pid), [])
        self.inputs.reset(pid, chats)

    def adjust(self) -> None:
        level = int(self.level.currentData())
        self.rule.setEnabled(level >= 2)
        if level < 2:
            self.rule.blockSignals(True)
            self.rule.setCurrentIndex(self.rule.findData("majority"))
            self.rule.blockSignals(False)
        self.threshold_box.setVisible(self.rule.currentData() == "fixed")
        self.review_hint.setVisible(level >= 2)

    def reload_profiles(self) -> None:
        def got(updated):
            self.profiles[:] = [p for p in updated["connections"] if p["transport"] != "cli"]
            if not self.prior:
                for member in self.members:
                    if not member.get("profile") and self.profiles:
                        member["profile"] = self.profiles[0]["id"]
            self.seats.profiles = self.profiles
            self.seats.draw()
            self.missing.setVisible(not self.profiles)
            self.send.setEnabled(bool(self.profiles))
        team_call(self.ctx, "catalog", {"project": self.project.currentData()}, got, owner=self, get=True)

    def cancel(self) -> None:
        if self.ctx.window:
            self.ctx.window.documents.close(self)

    def data(self) -> dict:
        allowance = None if self.unlimited.isChecked() else self.allowance.value()
        rule = self.rule.currentData()
        data = {"name": self.name.text(), "project": self.project.currentData(), "discussion": self.inputs.value(),
                "roster": [{k: v for k, v in m.items() if k != "task"} for m in self.members],
                "brief": {"objective": self.objective.toPlainText(), "exclusions": self.exclusions.text(),
                          "criteria": lines_of(self.criteria.toPlainText()),
                          "assignments": [m.get("task") or "" for m in self.members],
                          "files": lines_of(self.files.toPlainText()), "allowance": allowance,
                          "review": {"level": int(self.level.currentData()), "rule": rule,
                                     "threshold": self.threshold.value() if rule == "fixed" else None},
                          "language": self.ctx.text.lang}}
        if self.reuse:
            data.update(team=self.prior["id"], revision=self.prior["revision"])
        self.policy.apply(data)
        if not data["brief"]["review"]["level"] and any(m["grade"] == "auditor" for m in self.members):
            data["brief"]["review"]["rule"] = "advisory"
        return data

    def preflight(self) -> None:
        ctx, tt = self.ctx, self.ctx.tt
        self.issue.setText("")
        if not self.name.text().strip() or not self.objective.toPlainText().strip() \
                or not lines_of(self.criteria.toPlainText()):
            self.issue.setText(ctx.dt("team.fill"))
            return
        try:
            data = self.data()
        except Exception as error:  # noqa: BLE001
            self.issue.setText(team_error(ctx, error))
            return
        self.send.setEnabled(False)

        def checked(result):
            self.send.setEnabled(True)
            brief = data["brief"]
            sheet = Sheet(ctx, self, tt("preflight"), note(tt("launchHint")), text_block(brief["objective"]),
                          text_block("\n".join(brief["criteria"])),
                          label(tt("minimum") + " · " + str(result["minimum"]), bold=True),
                          fold(tt("forecastStart"), forecast_view(ctx, result.get("forecast"))),
                          result.get("uncovered") and note(tt("uncovered") + " · " + ", ".join(result["uncovered"]), True),
                          result.get("mandate") and fold(tt("policyCurrent"), json_view(result["mandate"]),
                                                         json_view(result.get("jobs"))),
                          result.get("baseline") and fold(tt("wsBase"), json_view(result["baseline"])),
                          brief["review"]["rule"] == "advisory" and note(tt("advisory")),
                          brief["allowance"] is not None and result["minimum"] > brief["allowance"]
                          and note(tt("plannedPause"), True),
                          [column(label("S%d · %s" % (i + 1, tt(self.members[i]["grade"])), bold=True),
                                  team_card(ctx, c, self)) for i, c in enumerate(result["cards"])],
                          fold(tt("connections") + " · CLI", [team_card(ctx, c, self) for c in
                                                              self.catalog["connections"] if c["transport"] == "cli"]),
                          [source_fold(ctx, m) for m in result.get("materials") or []],
                          result.get("partialToken") and note(tt("partialHint"), True),
                          [note(x["seat"] + " · " + tt(x["reason"]), True) for x in result.get("issues") or []],
                          height=680)
            ticket = result.get("token") or result.get("partialToken")
            if ticket:
                def launch(b):
                    def launched(saved):
                        sheet.close()
                        self.section.refresh()
                        self.cancel()
                        self.section.open_team(saved["id"])
                    sheet.call("launch", {"token": ticket, "partial": bool(result.get("partialToken"))}, launched,
                               sender=b)
                sheet.footer(sheet.action(tt("partial" if result.get("partialToken") else "launch"), launch,
                                          primary=True))

        def failed(error):
            self.send.setEnabled(True)
            self.issue.setText(team_error(ctx, error))
        team_call(ctx, "preflight", data, checked, failed, owner=self)


# --- one team -------------------------------------------------------------------------------------------------------

class TeamDoc(Document):
    """One team: polls its view by revision (0.7 s while a turn runs, 4 s otherwise) and redraws on change."""

    def __init__(self, section: TeamsSection, ident: str, run: str = ""):
        super().__init__(section.ctx, "team:" + ident)
        self.section, self.ident, self.run = section, ident, run
        self.state: dict | None = None
        self.catalog: dict | None = None
        self.revision, self.controller, self.busy = -1, False, False
        self.seat_cards: dict[str, QWidget] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.scroll = Scroll(self, margins=16)
        layout.addWidget(self.scroll)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self.refresh(True))
        team_call(self.ctx, "catalog", {}, self.got_catalog, self.failed, owner=self, get=True)

    def title(self) -> str:
        return self.state["name"] if self.state else self.ctx.tt("teams")

    def icon_name(self) -> str:
        return "team"

    def got_catalog(self, catalog: dict) -> None:
        self.catalog = catalog
        self.refresh()

    def failed(self, error) -> None:
        self.scroll.clear()
        self.scroll.add(note(team_error(self.ctx, error), True))
        self.scroll.add(row(button(self.ctx.tt("teams"), self.section.open_home)))
        self.scroll.finish()

    def refresh(self, automatic: bool = False) -> None:
        self.timer.stop()
        if self.catalog is None:
            return
        query = {"id": self.ident, "run": self.run}
        if automatic:
            query.update(since=str(self.revision), controller=str(int(self.controller)))
        self.ctx.call("/api/team/view", query, lambda s: self.got(s, automatic),
                      lambda e: self.failed(e) if not automatic else self.timer.start(5000),
                      owner=self, slot="team:" + self.ident, method="GET")

    def got(self, state: dict, automatic: bool) -> None:
        if state.get("unchanged"):
            self.timer.start(700 if self.busy else 4000)
            return
        if not automatic or self.revision != state["revision"] or state.get("recovery") \
                or self.controller != state["controls"]:
            if automatic and has_focus_inside(self):
                self.timer.start(1500)  # the owner is typing on the page: redraw after
                return
            self.state = state
            self.revision, self.controller = state["revision"], state["controls"]
            self.busy = bool(state["run"].get("active")) or bool(state.get("writing"))
            if not self.run:
                self.run = state["run"]["id"]
            position = self.scroll.area.verticalScrollBar().value()
            self.render()
            QTimer.singleShot(0, lambda: self.scroll.area.verticalScrollBar().setValue(position))
            if self.ctx.window:
                self.ctx.window.documents._retitle(self)
        if state.get("current") and not state.get("recovery") and (
                self.busy or state["run"]["status"] not in ("accepted", "stopped")):
            self.timer.start(700 if self.busy else 4000)

    def focus_seat(self, seat: str) -> None:
        widget = self.seat_cards.get(seat)
        if widget is not None:
            widget.show()
            self.scroll.area.ensureWidgetVisible(widget)

    # --- actions ----------------------------------------------------------------------------------------------------
    def control(self, action: str, extra: dict | None = None, done=None, fail=None) -> None:
        state = self.state
        team_call(self.ctx, "control", {"id": state["id"], "run": state["run"]["id"], "revision": state["revision"],
                                        "action": action, **(extra or {})},
                  lambda _r: (done and done(), self.refresh()), fail, owner=self)

    def decision(self, text: str, action: str, extra: dict | None = None, fields=(), prepare=None,
                 reason_key: str = "reason") -> QWidget:
        ctx, tt = self.ctx, self.ctx.tt

        def open_():
            reason = text_area("", 3)
            sheet = Sheet(ctx, self, text, list(fields),
                          labeled(tt("terms" if action == "agreement" else reason_key), reason), width=560, height=420)

            def go(b):
                if not reason.toPlainText().strip():
                    raise ValueError("team.required")
                data = {**(extra or {}), reason_key: reason.toPlainText(), **(prepare() if prepare else {})}
                b.setEnabled(False)
                self.control(action, data, sheet.close, lambda e: (b.setEnabled(True), sheet.fail(e)))
            sheet.add(row(sheet.action(text, go, primary=True)))
        return button(text, open_)

    def preview_turn(self, seat: str, mode: str, note_text: str | None = None) -> None:
        ctx, tt, state = self.ctx, self.ctx.tt, self.state

        def shown(data):
            sheet = Sheet(ctx, self, tt("exact") + " · " + seat,
                          team_card(ctx, {**data["card"], "evidence": data.get("evidence")}, self),
                          label(tt("reservation") + " · " + team_cost(ctx, data.get("reserve")), bold=True),
                          pre(data["prompt"], ltr=False, lines=30), height=680)
            sheet.footer(sheet.action(tt("simulate" if ctx.meta.get("demo") else "send"), lambda b: sheet.call(
                "dispatch", {"token": data["token"]}, lambda _r: (sheet.close(), self.refresh()), sender=b),
                primary=True))
        team_call(ctx, "preview", {"id": state["id"], "revision": state["revision"], "seat": seat, "mode": mode,
                                   "note": note_text}, shown, owner=self)

    def stop(self) -> None:
        if confirm(self, self.ctx.tt("stopConfirm"), danger=True):
            self.control("stop")

    def setup(self, reuse: bool) -> None:
        self.section.create(self.state, reuse)

    def workspace_button(self, seat: str, can_create: bool) -> QWidget:
        binding = {"team": self.state["id"], "run": self.state["run"]["id"], "seat": seat}
        return button(self.ctx.tt("workspace"), lambda: open_copies(self.ctx, self, team=binding,
                                                                    refresh=self.refresh, can_create=can_create),
                      icon_name="branch")

    # --- the page ---------------------------------------------------------------------------------------------------
    def render(self) -> None:
        ctx, tt = self.ctx, self.ctx.tt
        state, catalog = self.state, self.catalog
        run, usage, delivery = state["run"], state["usage"], state.get("delivery")
        closed = run["status"] in ("accepted", "stopped")
        s = self.scroll
        s.clear()
        self.seat_cards = {}
        top = [button(tt("refresh"), self.refresh, icon_name="refresh"), button(tt("template"), lambda: self.setup(False)),
               button(tt("saveReport"), lambda: save_report(ctx, self, state)),
               button(tt("archiveTitle"), lambda: team_archives(ctx, self, state, None)),
               button(tt("observe"), lambda: team_observer(ctx, self, state)),
               button(tt("insights"), lambda: team_insights(ctx, self, state))]
        if state.get("current") and closed and not run.get("active"):
            top.append(button(tt("repeat"), lambda: self.setup(True), primary=True))
        if len(state["runs"]) > 1:
            runs = combo([(r["id"], "%d · %s" % (i + 1, r["objective"])) for i, r in enumerate(state["runs"])], run["id"],
                         lambda v: (setattr(self, "run", v), self.refresh()))
            top.append(labeled(tt("history"), runs))
        commands = [label(tt("active" if run.get("active") else run["status"]), bold=True, wrap=False),
                    label(tt("remaining") + " · " + (str(run["remaining"]) if run.get("remaining") is not None else "∞"),
                          wrap=False),
                    inbox_button(ctx, self, state, self.focus_seat)]
        notes = []
        if state.get("recovery"):
            notes.append(note(tt("recoverHint" if run.get("active") else "restart"), True))
            commands.append(button(tt("recover" if run.get("active") else "claim"), lambda: self.control("recover"),
                                   primary=True))
        elif state.get("current") and not state.get("controls") and not closed:
            notes.append(note(tt("teamController")))
            commands.append(button(ctx.t("stop"), self.stop, icon_name="stop", danger=True))
        elif state.get("current") and not closed:
            if not run.get("active"):
                top.append(button(tt("handover"), lambda: self.control("handover")))
            if run["status"] == "ready":
                commands.append(button(ctx.t("pause"), lambda: self.control("pause"), icon_name="pause"))
            elif not run.get("active") and run.get("remaining") != 0:
                commands.append(button(ctx.t("resume"), lambda: self.control("resume"), icon_name="play"))
            if not run.get("active") and run.get("remaining") == 0:
                amount = Number(run.get("allowance") or 1, 1000000)
                amount.setAccessibleName(tt("max"))

                def more():
                    try:
                        self.control("continue", {"amount": amount.value()})
                    except ValueError as error:
                        ctx.toast(team_error(ctx, error))
                commands += [amount, button(tt("continue"), more)]
            commands.append(button(ctx.t("stop"), self.stop, icon_name="stop", danger=True))
        can_edit = state.get("current") and state.get("controls") and not closed and not state.get("recovery") \
            and not run.get("active") and not state.get("writing")
        if run.get("pauseReason") and run["status"] == "paused":
            notes.append(note(tt(run["pauseReason"]), True))
        if state.get("writing"):
            notes.append(note(tt("workspace") + " · " + ", ".join(state["writing"])))
        if can_edit and run["status"] == "ready" and state["ready"]:
            commands.append(button(tt("batch"), lambda: team_batch(ctx, self, state, self.refresh), primary=True))
        s.add(line_of(top))
        s.add(heading(state["name"]))
        s.add(card(line_of(commands), *notes))
        if run.get("active") and not state.get("recovery"):
            s.add(note(tt("pendingHint")))
        if run["status"] == "paused":
            s.add(note(tt("pausedHint"), True))
        last = run["attempts"][-1] if run["attempts"] else None
        if last and last.get("error"):
            s.add(note(team_error(ctx, last["error"]), True))
        s.add(stats(ctx, [("usage", usage["calls"]), ("tokens", usage["tokens"]),
                          ("cost", team_cost(ctx, None if usage["calls"] and usage["unpriced"] == usage["calls"]
                                             else usage["cost"])),
                          ("unknownUsage", usage["unknown"]), ("unpriced", usage["unpriced"])]))
        brief = [text_block(run["objective"]),
                 run.get("exclusions") and text_block(tt("exclusions") + " · " + run["exclusions"]),
                 label(tt("checklist"), bold=True), [text_block(k + " · " + v) for k, v in run["criteria"].items()],
                 [source_fold(ctx, x) for x in run.get("sources") or []],
                 [note(k + " · " + tt("skipped") + " · " + tt(r), True) for k, r in (run.get("skipped") or {}).items()],
                 run.get("initialIssues") and fold(tt("launchIssues"), [note(x["seat"] + " · " + tt(x["reason"]), True)
                                                                         for x in run["initialIssues"]]),
                 run.get("plan") and fold(tt("plan"), text_block(run["plan"])),
                 run.get("recoveryCheck") and fold(tt("recover"), json_view(run["recoveryCheck"])),
                 run.get("checkpoints") and fold(tt("archiveTitle"), json_view(run["checkpoints"]))]
        s.add(card(box(brief)))
        s.add(self.directory(can_edit, closed))
        if delivery:
            s.add(self.report(closed))
        s.add(fold(tt("attempts") + " · " + str(len(run["attempts"])), [fold(" · ".join(
            [a["seat"], tt(a["mode"]), tt(a["status"]), when_text(ctx, a["started"])]),
            a.get("error") and text_block(team_error(ctx, a["error"])),
            pre(a.get("proposal") or json.dumps(a.get("reply") or {}, ensure_ascii=False, indent=2),
                ltr=False, lines=20),
            text_block(tt("tokens") + " · " + str((a.get("usage") or {}).get("tokens", "—")) + " · " + tt("cost") +
                       " · " + team_cost(ctx, (a.get("usage") or {}).get("estimated"))))
            for a in reversed(run["attempts"])]))
        s.add(fold(tt("decisions"), [json_view(d) for d in run["decisions"]]))
        s.finish()

    def directory(self, can_edit: bool, closed: bool) -> QWidget:
        ctx, tt, state, catalog = self.ctx, self.ctx.tt, self.state, self.catalog
        run = state["run"]
        parts = [heading(tt("roster"), 2)]
        if can_edit:
            parts.append(governance(ctx, self, state, catalog, self.refresh))
        if can_edit or (closed and run.get("memory")):
            parts.append(row(button(tt("memoryTitle"), lambda: team_memory(ctx, self, state, self.refresh))))
        if can_edit:
            parts.append(line_of([button(tt("edit_" + k), lambda k=k: team_amend(ctx, self, state, catalog, self.refresh, k))
                                  for k in ("staff", "requirements", "limits")]))
        members: list = []

        def ordered(parent):
            for seat in run["seats"].values():
                if seat["parent"] == parent:
                    members.append(seat)
                    ordered(seat["id"])
        ordered("owner")

        def dependents(key):
            return [m for m in members if m["parent"] == key]

        def links(seat):
            return list(dict.fromkeys([c["id"] for c in dependents(seat["id"])] + (seat.get("after") or [])))
        tree: dict[str, tuple[QWidget, QToolButton | None]] = {}

        def visible_rows():
            visible = {"owner"}
            for seat in members:
                widget, toggle = tree[seat["id"]]
                collapsed = run["id"] + seat["id"] in COLLAPSED
                shown = seat["parent"] in visible
                widget.setVisible(shown)
                if not collapsed and shown:
                    visible.add(seat["id"])
                if toggle is not None:
                    toggle.setArrowType(closed_arrow() if collapsed else Qt.ArrowType.DownArrow)
                    toggle.setText(tt("reportsTo") + " · " + str(len(dependents(seat["id"]))))

        def expand_all():
            for m in members:
                COLLAPSED.discard(run["id"] + m["id"])
            visible_rows()
        if len(members) > 1:
            parts.append(line_of(button(tt("allSeats"), expand_all), fold(tt("dependencyView"), [text_block(
                m["id"] + " · " + (m.get("task") or "") + "\n" + tt("after") + " · " + (", ".join(links(m)) or "—"))
                for m in members])))
        for seat in members:
            widget, toggle = self.seat_card(seat, members, dependents, can_edit, closed)

            def flip(key=seat["id"]):
                marker = run["id"] + key
                COLLAPSED.symmetric_difference_update({marker})
                visible_rows()
            if toggle is not None:
                toggle.clicked.connect(lambda _=False, f=flip: f())
            tree[seat["id"]] = (widget, toggle)
            self.seat_cards[seat["id"]] = widget
            parts.append(widget)
        visible_rows()
        for old in run.get("retired") or []:
            if old["id"] not in run["seats"] and old["grade"] in GRADES:
                parts.append(fold(old["id"] + " · " + tt("retire"), text_block(old.get("task", "")),
                                  run.get("project") and self.workspace_button(old["id"], False)))
        parts += self.meetings(members, closed)
        if run.get("agreements"):
            parts.append(fold(tt("agreements"), [text_block("%s v%s · %s → %s\n%s" % (
                a["name"], a["version"], a["manager"], ", ".join(a["affected"]), a["terms"])) for a in run["agreements"]]))
        if run.get("review_history"):
            parts.append(fold(tt("previousVotes"), [json_view(r) for r in run["review_history"]]))
        return card(box(parts))

    def seat_card(self, seat: dict, members: list, dependents, can_edit: bool, closed: bool):
        ctx, tt, state, catalog = self.ctx, self.ctx.tt, self.state, self.catalog
        run = state["run"]
        key = seat["id"]
        pair = next((p for p in state["ready"] if p[0] == key), None)
        frozen = key in run["frozen"]
        item = run["submissions"].get(key)
        profile = next((c for c in catalog["connections"] if c["id"] == seat.get("profile")), None)
        actions = []
        workers = seat["grade"] not in ("expert", "auditor")
        if run["status"] == "accepted" and item and workers:
            count = Number((run.get("defects") or {}).get(key, 0), 10000000, 0)
            actions.append(button(tt("outcome") + " · " + str((run.get("defects") or {}).get(key, "—")),
                                  lambda: owner_intent(ctx, self, state, self.refresh, tt("outcome"), "outcome",
                                                       lambda: {"seat": key, "count": count.value()},
                                                       [labeled(tt("outcomeCount"), count)])))
        if can_edit:
            actions.append(button(tt("edit_hold"), lambda: team_amend(ctx, self, state, catalog, self.refresh, "hold",
                                                                      seat)))
            if workers:
                actions.append(button(tt("reassign"), lambda: team_amend(ctx, self, state, catalog, self.refresh,
                                                                         "staff", seat)))
        if run.get("project") and workers:
            takeover = (run.get("takeovers") or {}).get(key) or (pair and pair[1] in ("report", "contribute"))
            actions.append(self.workspace_button(key, bool(takeover and state.get("controls") and
                                                           run["status"] == "ready" and not run.get("active"))))
        held = [o for o in run["objections"] if not o.get("resolution") and o["seat"] == key]
        status = "objection" if held and not frozen else seat_status(state, key)
        if state.get("controls") and not closed and not state.get("recovery"):
            if pair and not run.get("active") and run["status"] == "ready":
                actions.insert(0, button(tt("preview") + " · " + tt(pair[1]), lambda: self.preview_turn(key, pair[1]),
                                         primary=True))
            if not run.get("active") and item and workers:
                actions.append(self.decision(tt("return"), "return", {"seat": key}))
            if not run.get("active") and not frozen and seat["grade"] == "auditor":
                replacement = select([(c["id"], c["name"] + " · " + str(c.get("model")))
                                      for c in catalog["connections"] if c["transport"] != "cli"], seat.get("profile"))
                actions.append(self.decision(tt("replace"), "replace", {"seat": key},
                                             [note(tt("replaceHint"), True), labeled(tt("profile"), replacement)],
                                             lambda: {"profile": replacement.currentData()}))
            if not frozen or not run.get("active"):
                actions.append(button(tt("release" if frozen else "freeze"),
                                      lambda: self.control("release" if frozen else "freeze", {"seat": key})))
        if can_edit and seat["grade"] in GRADES and key != "S1":
            targets = [m for m in members if m["grade"] in GRADES and m["id"] != key and m["id"] != seat["parent"]
                       and GRADES.index(seat["grade"]) > GRADES.index(m["grade"])]
            if targets:
                move = QToolButton()
                move.setText(ctx.dt("team.moveTo"))
                move.setToolTip(tt("moveSeatHint"))
                move.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
                menu = QMenu(move)
                for target in targets:
                    menu.addAction(target["id"] + " · " + tt(target["grade"]), lambda t=target: team_amend(
                        ctx, self, state, catalog, self.refresh, "staff", {**seat, "parent": t["id"]}))
                move.setMenu(menu)
                actions.append(move)
        toggle = None
        if dependents(key):
            toggle = QToolButton()
            toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            toggle.setAutoRaise(True)
        spent = state["analytics"]["groups"]["member"].get(key)
        badge = label(key, bold=True, wrap=False)
        badge.setProperty("badge", True)
        badge_status = label(tt(status), wrap=False)
        badge_status.setProperty("badge", True)
        verdict = item and item.get("verdict")
        parts = [line_of(badge, label(tt(seat["grade"]), bold=True, wrap=False),
                         label("← " + (tt("owner") if seat["parent"] == "owner" else seat["parent"]), wrap=False),
                         badge_status, toggle),
                 spent and text_block(tt("usage") + " · " + str(spent["calls"]) + " · " + tt("cost") + " · " +
                                      team_cost(ctx, None if spent.get("unpriced") else spent["cost"])),
                 ((run.get("mandate") or {}).get("efforts") or {}).get(seat.get("profile")) and text_block(
                     tt("by_effort") + " · " + run["mandate"]["efforts"][seat["profile"]]),
                 label(" · ".join(x for x in ((profile or {}).get("name") or tt("unavailable"), (profile or {}).get("model"),
                                              seat.get("specialty")) if x), muted=True),
                 seat.get("task") and text_block(seat["task"]),
                 seat.get("after") and text_block(tt("after") + " · " + ", ".join(seat["after"])),
                 any(key in ids for ids in (run.get("holds") or {}).values()) and note(tt("frozen"), True),
                 run["directions"].get(key) and note(run["directions"][key]),
                 item and item.get("report") and key != "S1" and fold(tt("submitted"), text_block(item["report"])),
                 verdict and text_block(tt({"approve": "positive", "return": "negative"}.get(verdict, verdict)) + " · " +
                                        str(item.get("evidence"))),
                 item and item.get("checks") and fold(tt("checklist"), [text_block(" · ".join(
                     [i, tt(c["status"]), str(c.get("evidence", ""))])) for i, c in item["checks"].items()]),
                 [card(o.get("private") and label(tt("private"), bold=True),
                       [text_block(tt(k) + " · " + str(o.get(k, ""))) for k in ("conflict", "impact", "evidence",
                                                                                 "alternative")],
                       state.get("controls") and not closed and not run.get("active") and
                       self.decision(tt("resolve"), "resolve", {"key": o["id"]}), accent="#d08a00") for o in held],
                 actions and line_of(actions),
                 state.get("current") and state.get("controls") and not closed and
                 seat_intents(ctx, self, state, seat, self.refresh, self.preview_turn)]
        depth, head = 0, seat["parent"]
        while head != "owner" and head in run["seats"]:
            depth += 1
            head = run["seats"][head]["parent"]
        frame = card(box(parts))
        holder = column(frame)
        holder.layout().setContentsMargins(min(depth * 20, 120), 0, 0, 0)  # mirrored in right-to-left layouts
        return holder, toggle

    def meetings(self, members: list, closed: bool) -> list:
        ctx, tt, state = self.ctx, self.ctx.tt, self.state
        run, delivery = state["run"], state.get("delivery")
        parts = []
        seats = [s for s in members if s["grade"] not in ("expert", "auditor")]
        meetings = run.get("meetings") or []
        current = next((m for m in meetings if not m.get("outcome")), None)
        if meetings:
            parts.append(heading(tt("meetings"), 3))
        for m in meetings:
            finished = len(m["answers"]) == len(m["people"])
            tile = [line_of(label(ctx.t("mode_" + m["mode"]), bold=True), label(", ".join(m["people"]))),
                    text_block(m["question"]), text_block(m.get("expected", "")),
                    [fold(i, text_block(a)) for i, a in m["answers"].items()],
                    m.get("outcome") and text_block(m["outcome"]),
                    m.get("dissent") and text_block(tt("dissent") + " · " + m["dissent"])]
            if not m.get("outcome") and state.get("controls") and not closed and not run.get("active"):
                def finish(adopt, m=m):
                    dissent = text_area("", 2)
                    return self.decision(tt("adopt" if adopt else "closeMeeting"), "closeMeeting",
                                         {"key": m["id"], "adopt": adopt},
                                         [note(tt("meetingHint")), labeled(tt("dissent"), dissent)],
                                         lambda: {"dissent": dissent.toPlainText()})
                tile.append(line_of(finished and finish(True), finish(False)))
            parts.append(card(box(tile)))
        if len(seats) >= 2 and state.get("controls") and not closed and not run.get("active"):
            buttons = []
            if not current and not delivery and (not run.get("planning") or run.get("plan")):
                mode = select([(k, ctx.t("mode_" + k)) for k in ("discuss", "ask", "blind")], "blind")
                expected = text_field(limit=4000)
                people = [(s, tick(s["id"] + " · " + tt(s["grade"]))) for s in seats]
                for s, t in people:
                    t.setEnabled(s["id"] not in run["frozen"])
                buttons.append(self.decision(tt("meet"), "meet", {}, [note(tt("meetingHint")), mode,
                                                                      labeled(tt("expected"), expected),
                                                                      [t for _, t in people]],
                                             lambda: {"people": [s["id"] for s, t in people if t.isChecked()],
                                                      "mode": mode.currentData(), "expected": expected.text()},
                                             "question"))
            subject = text_field(limit=100)
            affected = [(s, tick(s["id"] + " · " + tt(s["grade"]))) for s in seats]
            buttons.append(self.decision(tt("agreement"), "agreement", {}, [labeled(tt("subject"), subject),
                                                                            label(tt("affected"), bold=True),
                                                                            [t for _, t in affected]],
                                         lambda: {"name": subject.text(),
                                                  "affected": [s["id"] for s, t in affected if t.isChecked()]}))
            parts.append(line_of(buttons))
        return parts

    def report(self, closed: bool) -> QWidget:
        ctx, tt, state = self.ctx, self.ctx.tt, self.state
        run, delivery = state["run"], state["delivery"]
        version = delivery["version"]
        result = run["submissions"]["S1"]
        can = state.get("controls") and not closed and not run.get("active") and not state.get("writing")
        parts = [heading(tt("report") + " · " + version[:8], 2), text_block(result["report"]),
                 row(button(ctx.t("copy"), lambda: copy_text(ctx, result["report"]), icon_name="copy")),
                 label(tt("evidence"), bold=True),
                 [text_block(k + " · " + (v or "—")) for k, v in result["evidence"].items()],
                 fold(tt("coverage"), json_view(state.get("coverage"))),
                 line_of(label(tt("review"), bold=True), label(tt(delivery["review"])))]
        if delivery.get("missing"):
            parts.append(note(tt("missing") + " · " + ", ".join(delivery["missing"]), True))
        for ident in delivery.get("holds") or []:
            finding = next((f for f in run["findings"] if f["id"] == ident), {})
            parts.append(note(" · ".join([tt("hold"), ident, finding.get("criterion", ""), finding.get("evidence", "")]),
                              True))
            if can:
                parts.append(row(self.decision(tt("waive"), "waive", {"version": version, "key": ident})))
        if delivery.get("waived"):
            parts.append(note(tt("waived") + " · " + ", ".join(delivery["waived"]), True))
        for r in run["resolutions"]:
            if r["version"] == version and not r.get("waive"):
                parts.append(note(" · ".join([tt("rechecked"), r["key"], r.get("seat", ""), r.get("reason", "")])))
        if can and (state.get("ownerVote") or delivery["review"] == "owner"):
            vote = select([("approve", tt("approve")), ("return", tt("return"))], "approve")
            name = "vote" if state.get("ownerVote") else "adjudicate" if run["review"].get("rule") == "advisory" else "tie"
            parts.append(row(self.decision(
                tt(name), "vote" if state.get("ownerVote") else "tie", {"version": version},
                [labeled(tt("review"), vote)],
                lambda: {"verdict": vote.currentData()} if state.get("ownerVote") else
                {"decision": "approved" if vote.currentData() == "approve" else "returned"})))
        if can and delivery.get("ready"):
            parts.append(row(button(tt("accept"), lambda: self.control("accept", {"version": version}), primary=True)))
        return card(box(parts))

    def closing(self) -> None:
        self.timer.stop()


# --- demo simulation ---------------------------------------------------------------------------------------------

def team_demo(ctx: Context, parent) -> None:
    """Demo only: a sample assignment simulated in memory. Every edit drops the simulated decisions."""
    if not ctx.meta.get("demo"):
        return
    d = ctx.text.demo
    controls: dict[str, QWidget] = {}
    holders: dict[str, QWidget] = {}
    summary = box()
    sheet = Sheet(ctx, parent, d("title"), label(d("intro"), muted=True), width=640, height=640)
    form = QWidget()
    from PySide6.QtWidgets import QGridLayout
    layout = QGridLayout(form)
    layout.setContentsMargins(0, 0, 0, 0)
    state = {"version": 0, "next": None}

    def field(key, values, initial=None):
        if values:
            items = [(str(v), "%d · %s" % (i + 1, d("levels.%d" % i)) if key == "level" else
                      d("split" if v == "tie" else v)) for i, v in enumerate(values)]
            widget = combo(items, str(initial) if initial is not None else None)
            widget.currentIndexChanged.connect(lambda _i: update([]))
        else:
            widget = Number(initial, 1000000)
            widget.textEdited.connect(lambda _t: update([]))
        controls[key] = widget
        holder = labeled(d(key), widget)
        holders[key] = holder
        index = len(holders) - 1
        layout.addWidget(holder, index // 2, index % 2)
    field("scenario", ["report", "code"])
    field("staffing", ["supervised", "delegated", "hierarchy"])
    field("review", ["optional", "selected", "all"])
    field("level", [1, 2, 3, 4])
    field("panel", ["majority", "tie", "critical"])
    field("edits", ["ask", "repeat"])
    for key in ("tests", "builds"):
        field(key, ["disabled", "ask", "automatic"])
    field("seats", None, 5)
    field("allowance", None, (ctx.meta.get("defaults") or {}).get("max_run") or 10)
    next_button = button("", primary=True)
    reset = button(d("more"))
    sheet.add(form, summary, line_of(reset, next_button))

    def value(key):
        widget = controls[key]
        return widget.currentData() if hasattr(widget, "currentData") else widget.text()

    def clear():
        lay = summary.layout()
        while lay.count():
            item = lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def update(choices):
        state["version"] += 1
        seq = state["version"]
        data = {k: value(k) for k in controls}
        code = data["scenario"] == "code"
        active = bool(choices)
        try:
            data["seats"] = controls["seats"].value()
            data["allowance"] = controls["allowance"].value()
        except ValueError:
            clear()
            return
        data["level"] = 0 if data["review"] == "optional" else int(data["level"])
        holders["panel"].setVisible(data["level"] == 4 and not (not code and data["review"] == "selected"))
        for k, widget in controls.items():
            widget.setEnabled(not active and not (not code and k in ("staffing", "edits", "tests", "builds"))
                              and not (k == "level" and not data["level"]))
        reset.setVisible(active)
        form.setVisible(not active)
        next_button.setEnabled(False)

        def shown(result):
            if seq != state["version"]:
                return
            clear()
            preview, usage, steps = result["preview"], result["usage"], result["steps"]
            status = {"blocked": d("blocked", n=preview["seats"]), "continue": d("paused"), "done": d("done"),
                      "accept": d("ready"), "tie": d("dispute"), "waive": d("risk")}.get(result["next"])
            lay = summary.layout()
            if active:
                staffed = "staffed" in steps
                auditors = result["seats"] - 1 - int(staffed)
                lay.addWidget(card(label(d(data["scenario"]), bold=True), label(
                    d("architect") + (" → " + d("senior") if staffed else "") +
                    (" · " + d("audit", n=auditors) if auditors > 0 else ""))))
            lay.addWidget(line_of(label(d("occupied", n=result["seats"]) if active else d("preview", n=preview["seats"]),
                                        bold=True),
                                  label(d("callCount", n=usage["counts"].get("dispatches", 0))),
                                  label(d("left", n=usage["remaining"]))))
            if not active and not preview.get("blocked"):
                lay.addWidget(label(d("prompts"), bold=True))
                for i, k in enumerate(preview["prompts"]):
                    lay.addWidget(label("%d. %s" % (i + 1, d(k))))
            if steps:
                lay.addWidget(label(" · ".join(d("steps." + k) for k in steps)))
            if result.get("diff"):
                lay.addWidget(pre(result["diff"], lines=20))
            if not code and "submit" in steps:
                lay.addWidget(label(d("answer"), bold=True))
            if (result.get("delivery") or {}).get("waived"):
                lay.addWidget(note(d("waived"), True))
            if status:
                lay.addWidget(note(status, bool(preview.get("blocked")) or result["next"] in ("continue", "waive", "tie")))
            hidden = result["next"] in ("blocked", "done")
            next_button.setVisible(not hidden)
            next_button.setText("" if hidden else d(result["next"], n=data["allowance"]))
            state["next"] = lambda: update(choices + [result["next"]])
            next_button.setEnabled(True)
            (reset if hidden else next_button).setFocus()

        def failed(_error):
            if seq != state["version"]:
                return
            clear()
            summary.layout().addWidget(note(d("error"), True))
            next_button.setVisible(True)
            next_button.setText(d("retry"))
            state["next"] = lambda: update(choices)
            next_button.setEnabled(True)
        ctx.call("/api/team/simulate", {**data, "decisions": choices}, shown, failed, owner=sheet)
    reset.clicked.connect(lambda _=False: update([]))
    next_button.clicked.connect(lambda _=False: state["next"] and state["next"]())
    update([])


SECTIONS = (TeamsSection,)
