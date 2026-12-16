"""The Settings section: no navigator page of its own, only pages of the Settings dialog, most used first —
participants, API providers, new chat defaults, optional components, CLI updates and work mode."""
from __future__ import annotations

from PySide6.QtWidgets import QFormLayout, QSpinBox, QWidget

from .desktop_participants import ComponentsView, ParticipantsPanel, UpdatesView, edit_profile, info_of
from .desktop_widgets import (Scroll, Section, button, card, checkbox, column, combo, confirm, heading, label, row,
                              who)


class SettingsSection(Section):
    key = "settings"
    icon_name = "gear"

    def title(self) -> str:
        return self.ctx.dt("settings")

    def settings_pages(self):
        ctx = self.ctx
        return [("participants", ctx.dt("set.participantsTitle"), self.participants_page),
                ("api", ctx.dt("set.apiTitle"), self.api_page),
                ("defaults", ctx.dt("set.defaultsTitle"), self.defaults_page),
                ("components", ctx.dt("set.componentsTitle"), lambda parent: ComponentsView(ctx, parent)),
                ("updates", ctx.dt("set.updatesTitle"), lambda parent: UpdatesView(ctx, parent)),
                ("work", ctx.dt("set.workTitle"), self.work_page)]

    def participants_page(self, parent) -> QWidget:
        lead = label(self.ctx.dt("set.participantsLead"), muted=True)
        lead.setContentsMargins(8, 4, 8, 0)
        page = column(lead, ParticipantsPanel(self.ctx, None, parent, full=True), spacing=0)
        page.layout().setStretch(1, 1)
        return page

    def api_page(self, parent) -> QWidget:
        ctx = self.ctx
        page = Scroll(parent)

        def render(_=None):
            page.clear()
            page.add(label(ctx.dt("set.apiLead"), muted=True))
            page.add(row(button(ctx.t("apiAdd"), lambda: edit_profile(ctx, page), icon_name="plus", primary=True)))
            profiles = [i for i in ctx.meta.get("order") or [] if info_of(ctx, i).get("api")]
            if not profiles:
                page.add(label(ctx.dt("set.noProfiles"), muted=True))
            else:
                from .desktop_participants import api_card, card_head
                for ident in profiles:
                    page.add(api_card(ctx, page, ident, info_of(ctx, ident), card_head(ctx, ident), None, None, None))
            page.finish()
        ctx.meta_changed.connect(render)
        page.destroyed.connect(lambda: _disconnect(ctx.meta_changed, render))
        render()
        return page

    def defaults_page(self, parent) -> QWidget:
        ctx = self.ctx
        page = Scroll(parent)
        d = ctx.meta.get("defaults") or {}
        save = lambda patch: ctx.call("/api/defaults", patch, lambda r: ctx.refresh_meta())  # noqa: E731
        page.add(label(ctx.dt("set.defaultsLead"), muted=True))
        form_box = QWidget()
        form = QFormLayout(form_box)
        form.addRow(ctx.t("mode"), combo([(m, ctx.t("mode_" + m)) for m in ("discuss", "blind", "ask")],
                                         d.get("mode", "discuss"), lambda v: save({"mode": v})))
        order = [i for i in ctx.meta.get("order") or [] if info_of(ctx, i).get("found")]
        if order:
            form.addRow(ctx.dt("set.firstSpeaker"), combo([(i, who(ctx, i)) for i in order], d.get("first"),
                                                          lambda v: save({"first": v})))
        pause = QSpinBox()
        pause.setRange(1, 100)
        pause.setValue(int(d.get("max_run") or 10))
        pause.setSuffix(" " + ctx.t("replies"))
        pause.editingFinished.connect(lambda: save({"max_run": pause.value()}))
        form.addRow(ctx.t("autoPause"), pause)
        page.add(form_box)
        web = checkbox(ctx.t("web"), bool(d.get("web")), lambda on: save({"web": on}))
        brief = checkbox(ctx.t("brief"), bool(d.get("brief")), lambda on: save({"brief": on}))
        page.add(card(web, label(ctx.t("webHelp"), muted=True), brief, label(ctx.t("briefHelp"), muted=True)))
        page.add(label(ctx.t("materials") + ": " + str(d.get("chat_dir") or ".tablerond"), muted=True))
        page.finish()
        return page

    def work_page(self, parent) -> QWidget:
        ctx = self.ctx
        page = Scroll(parent)
        box = checkbox(ctx.t("workMode"), bool((ctx.meta.get("defaults") or {}).get("work_mode")))

        def toggled(on: bool):
            if on and not confirm(page, ctx.t("workModeConfirm")):
                box.blockSignals(True)
                box.setChecked(False)
                box.blockSignals(False)
                return
            ctx.call("/api/defaults", {"work_mode": on}, lambda r: ctx.refresh_meta())
        box.toggled.connect(toggled)
        page.add(heading(ctx.t("workMode"), 2))
        page.add(box)
        page.add(label(ctx.t("workModeHelp"), muted=True))
        page.finish()
        return page


def _disconnect(signal, slot) -> None:
    try:
        signal.disconnect(slot)
    except (RuntimeError, TypeError):
        pass


SECTIONS = (SettingsSection,)
