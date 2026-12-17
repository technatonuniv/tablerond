"""Library dialogs of the desktop window: connect a source and preview its sync, move, export (with the protected
archive), restore, continue in a new chat and Open in. Same routes, tokens and digests as web/library.js."""
from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QLineEdit, QPlainTextEdit, QVBoxLayout, QWidget

from .desktop_participants import component_offer, found, visible_controls
from .desktop_widgets import (Context, Dialog, Fold, JobWatch, Progress, Scroll, button, card, combo, copy_text, label,
                              mono_font, pick_file, pick_folder, row, size_text, who)

CONNECTORS = [("tablerond", "Tablerond"), ("codex", "Codex"), ("claude", "Claude Code"), ("gemini_cli", "Gemini CLI"),
              ("gemini_apps", "Gemini Apps (Takeout)"), ("antigravity", "Antigravity")]
DESTINATIONS = [("codex", "Codex"), ("claude", "Claude Code"), ("antigravity", "Antigravity"), ("gemini", "Gemini CLI"),
                ("gemini-apps", "Gemini Apps")]


def lib(ctx: Context, name: str, body: dict | None, done, fail=None, *, owner=None, get: bool = False) -> None:
    ctx.call("/api/library/" + name, body or {}, done, fail, owner=owner, method="GET" if get else "POST")


def path_row(ctx: Context, parent, placeholder: str, *, file: bool = False) -> tuple[QLineEdit, QWidget]:
    field = QLineEdit()
    field.setPlaceholderText(placeholder)

    def browse():
        path = pick_file(parent, placeholder) if file else pick_folder(parent, placeholder)
        if path:
            field.setText(path)
    return field, row(field, button(ctx.lt("browse"), browse), stretch=False)


def error_label() -> QWidget:
    widget = label("")
    widget.setStyleSheet("color: #c62828")
    return widget


def run_job(ctx: Context, parent, started: dict, done, slot: QVBoxLayout | None = None, fail=None) -> None:
    """Follow a library job with a progress bar and Stop in `slot` (or a small dialog)."""
    title = ctx.lt({"index": "indexing", "sync": "syncing", "export": "exporting", "scan": "previewSync"}.get(
        started.get("kind", ""), "running"))
    progress = Progress(ctx, title)
    holder = None
    if slot is not None:
        slot.addWidget(progress)
    else:
        holder = Dialog(parent, "Tablerond", width=460)
        holder.body.addWidget(progress)
        holder.show()

    def end():
        progress.deleteLater()
        if holder:
            holder.close()

    def update(p):
        if p.get("unit") == "items":  # a count of chats or passages; without a total the bar is busy
            count = f"{p.get('done', 0)}" + (f" / {p['total']}" if p.get("total") else "")
            progress.set(p.get("done", 0), p.get("total", 0), " · ".join(x for x in (title, count, p.get("label")) if x))
        else:
            progress.set(p.get("done", 0), p.get("total", 0), p.get("label") or None)

    def finished(r):
        end()
        if not (r or {}).get("cancelled") or "added" in (r or {}):  # a stopped scan has nothing to show
            done(r)
    watch = JobWatch(ctx, started["job"], finished, lambda e: (end(), (fail or ctx.error)(e)), update, owner=progress)
    progress.stopped.connect(watch.stop)
    if holder:
        holder.rejected.connect(watch.stop)  # closing the small dialog stops the job as Stop does


# --- connect and sync -----------------------------------------------------------------------------------------------

def connect_dialog(ctx: Context, parent, refresh) -> None:
    dialog = Dialog(parent, ctx.lt("connect"), width=560)
    form = dialog.form()
    connector = combo(CONNECTORS, "tablerond")
    path, path_box = path_row(ctx, dialog, ctx.lt("path"))
    path_label = label(ctx.lt("path"))
    profile = combo([("cli", "CLI"), ("app", "App"), ("ide", "IDE")], "cli")
    profile_label = label(ctx.lt("profile"))
    retention = combo([("index", ctx.lt("index")), ("snapshot", ctx.lt("snapshot")), ("mirror", ctx.lt("mirror"))],
                      "index")
    form.addRow(ctx.lt("connector"), connector)
    form.addRow(path_label, path_box)
    form.addRow(profile_label, profile)
    form.addRow(ctx.lt("retention"), retention)

    def sync():
        antigravity = connector.currentData() == "antigravity"
        profile.setVisible(antigravity)
        profile_label.setVisible(antigravity)
        path_label.setText(ctx.lt("takeoutPath") if connector.currentData() == "gemini_apps" else ctx.lt("path"))
        path.setPlaceholderText(path_label.text())
    connector.currentIndexChanged.connect(lambda _: sync())
    sync()
    dialog.buttons(ctx.lt("previewSync"))
    dialog.box.accepted.disconnect()

    def go():
        if connector.currentData() == "gemini_apps" and not path.text().strip():
            ctx.toast(ctx.lt("needPath"))
            return
        body = {"connector": connector.currentData(), "retention": retention.currentData(),
                "label": connector.currentText()}
        if path.text().strip():
            body["path"] = path.text().strip()
        if connector.currentData() == "antigravity":
            body["profile"] = profile.currentData()
        lib(ctx, "connect", body, lambda r: (dialog.accept(), sync_preview(ctx, parent, r["connection"], refresh)),
            owner=dialog)
    dialog.box.accepted.connect(go)
    dialog.exec()


def sync_preview(ctx: Context, parent, connection: str, refresh) -> None:
    def show(plan):
        dialog = Dialog(parent, ctx.lt("previewSync"), width=600)
        dialog.body.addWidget(label(" · ".join(f"{ctx.lt(k)}: {v}" for k, v in (plan.get("counts") or {}).items())))
        problems = plan.get("problems") or []
        if problems:
            text = "\n".join(p if isinstance(p, str) else ": ".join(str(x) for x in (
                p.get("item") or p.get("path") or p.get("kind"), p.get("reason") or p.get("problem") or p.get("message"))
                if x) for p in problems[:50])
            box = QPlainTextEdit(text)
            box.setReadOnly(True)
            box.setMaximumHeight(160)
            dialog.body.addWidget(Fold(f"{ctx.lt('problems')}: {len(problems)}", box))
        page = Scroll(dialog)
        boxes = []
        # On a first connection nothing is chosen yet: offer every project found rather than an empty choice.
        fresh = not any(p.get("selected") for p in plan.get("projects") or [])
        for p in plan.get("projects") or []:
            check = QCheckBox(f"{p.get('name') or p.get('native_id')} ({p.get('chats') or 0} {ctx.lt('chatsWord')})")
            check.setChecked(fresh or bool(p.get("selected")))
            boxes.append((p["native_id"], check))
            page.add(check)
        page.finish()
        if boxes:
            page.setMinimumHeight(min(320, 30 * len(boxes) + 20))
            dialog.body.addWidget(page, 1)
        everything = QCheckBox(ctx.lt("all"))
        everything.setChecked(not boxes)
        dialog.body.addWidget(everything)
        slot = QVBoxLayout()
        dialog.body.addLayout(slot)
        dialog.buttons(ctx.lt("apply"))
        dialog.box.accepted.disconnect()

        def ready():  # adding nothing is never what the owner meant: the button waits for a choice
            dialog.ok_button.setEnabled(everything.isChecked() or any(b.isChecked() for _, b in boxes))
        for box in [everything] + [b for _, b in boxes]:
            box.toggled.connect(ready)
        ready()

        def apply():
            projects = "all" if everything.isChecked() else [n for n, b in boxes if b.isChecked()]
            dialog.ok_button.setEnabled(False)

            def done(report):
                dialog.accept()
                ctx.toast(f"{ctx.lt('done')}: +{report.get('added', 0)} · {report.get('updated', 0)}")
                refresh()
            lib(ctx, "apply", {"token": plan["token"], "projects": projects},
                lambda started: run_job(ctx, dialog, started, done, slot,
                                        lambda e: (dialog.ok_button.setEnabled(True), ctx.error(e))), owner=dialog)
        dialog.box.accepted.connect(apply)
        dialog.exec()
    lib(ctx, "preview", {"connection": connection, "job": True}, lambda started: run_job(ctx, parent, started, show))


# --- move ---------------------------------------------------------------------------------------------------------

def move_dialog(ctx: Context, parent, ident: str, details: dict, refresh) -> None:
    def show(roots):
        projects = [n for n in roots.get("nodes") or [] if n.get("kind") == "project"]
        dialog = Dialog(parent, ctx.lt("move"))
        form = dialog.form()
        project = combo([("", ctx.lt("unassigned"))] + [(p["id"], p.get("title")) for p in projects],
                        (details.get("project") or {}).get("id") or "")
        folder = combo([("", ctx.lt("noFolder"))], "")
        form.addRow(ctx.lt("project"), project)
        form.addRow(ctx.lt("folder"), folder)

        def folders(result):
            folder.clear()
            folder.addItem(ctx.lt("noFolder"), "")
            for f in result.get("rows") or []:
                if f.get("kind") == "folder":
                    folder.addItem(f.get("title") or "—", f["id"])

        def load():
            folder.clear()
            folder.addItem(ctx.lt("noFolder"), "")
            if project.currentData():
                lib(ctx, "tree", {"view": "project", "node": "project:" + project.currentData()}, folders,
                    owner=dialog, get=True)
        project.currentIndexChanged.connect(lambda _: load())
        load()
        dialog.buttons(ctx.lt("moveTo"))
        dialog.box.accepted.disconnect()

        def move():
            def done(_):
                dialog.accept()
                ctx.toast(ctx.lt("done"))
                refresh()
            lib(ctx, "organize", {"op": "move", "items": [["conversation", ident]], "project": project.currentData() or None,
                                  "folder": folder.currentData() or None}, done, owner=dialog)
        dialog.box.accepted.connect(move)
        dialog.exec()
    lib(ctx, "tree", {"view": "project"}, show, get=True)


# --- export ------------------------------------------------------------------------------------------------------------

def export_dialog(ctx: Context, parent, scope: dict) -> None:
    def show(status):
        dialog = Dialog(parent, ctx.lt("export"), width=600)
        form = dialog.form()
        fmt = combo([("html", ctx.lt("html")), ("markdown", ctx.lt("markdown")), ("json", ctx.lt("json")),
                     ("archive", ctx.lt("portable"))], "html")
        preset = combo([("private", ctx.lt("private")), ("sharing", ctx.lt("sharing")), ("handoff", ctx.lt("handoff"))],
                       "private")
        form.addRow(ctx.lt("format"), fmt)
        form.addRow(ctx.lt("preset"), preset)
        form.addRow("", label(ctx.lt("noAnonymize"), muted=True))
        switches = {}
        for key in ("withArchived", "withAgents", "withAncestors", "withDescendants", "withFiles", "withKnowledge"):
            box = QCheckBox(ctx.lt(key))
            box.setChecked(key == "withAgents")
            switches[key] = box
            form.addRow("", box)
        folder, folder_box = path_row(ctx, dialog, ctx.lt("folder"))
        prefs = ctx.settings  # desktop.ini in the data folder, never the user profile
        folder.setText(prefs.value("libraryExportFolder", ""))  # the last folder used, a convenience only
        form.addRow(ctx.lt("folder"), folder_box)
        password = QLineEdit()
        password.setEchoMode(QLineEdit.EchoMode.Password)
        password.setEnabled(bool(status.get("encryption")))
        password_label = label(ctx.lt("password"))
        form.addRow(password_label, password)
        offer = component_offer(ctx, "encryption", "needEncryption", dialog, lambda r: password.setEnabled(True)) \
            if not status.get("encryption") else QWidget()
        dialog.body.addWidget(offer)
        summary = label("", muted=True, selectable=True)
        dialog.body.addWidget(summary)
        slot = QVBoxLayout()
        dialog.body.addLayout(slot)
        state = {"selection": None}

        def visible():
            archive = fmt.currentData() == "archive"
            password.setVisible(archive)
            password_label.setVisible(archive)
            offer.setVisible(archive and not status.get("encryption"))
        fmt.currentIndexChanged.connect(lambda _: visible())
        visible()

        def review(then=None):
            body = {"scope": scope, "archived": switches["withArchived"].isChecked(),
                    "agents": switches["withAgents"].isChecked(), "ancestors": switches["withAncestors"].isChecked(),
                    "descendants": switches["withDescendants"].isChecked()}

            def done(selection):
                state["selection"] = selection
                counts = selection.get("counts") or {}
                summary.setText(ctx.lt("willExport", n=counts.get("conversations", 0)) +
                                (f" · {ctx.lt('skipped')}: {counts['skipped']}" if counts.get("skipped") else ""))
                if then:
                    then()
            lib(ctx, "select", body, done, owner=dialog)
        for key in ("withArchived", "withAgents", "withAncestors", "withDescendants"):
            switches[key].toggled.connect(lambda _: review())
        dialog.buttons(ctx.lt("save"))
        dialog.box.accepted.disconnect()

        def save():
            if not folder.text().strip():
                ctx.toast(ctx.lt("noFolderChosen"))
                return
            if not state["selection"]:
                review(save)
                return
            selection = state["selection"]
            body = {"selection": selection["token"], "digest": selection["digest"], "format": fmt.currentData(),
                    "folder": folder.text().strip(), "preset": preset.currentData(),
                    "files": switches["withFiles"].isChecked(), "knowledge": switches["withKnowledge"].isChecked()}
            if password.text() and fmt.currentData() == "archive":
                body["password"] = password.text()
            prefs.setValue("libraryExportFolder", folder.text().strip())
            dialog.ok_button.setEnabled(False)

            def done(receipt):
                password.clear()
                state["selection"] = None
                dialog.ok_button.setEnabled(True)
                file = (receipt.get("files") or [receipt])[0]
                summary.setText(f"{ctx.lt('saved')}: {file.get('path')} · {size_text(file.get('bytes') or 0)} · "
                                f"SHA-256 {file.get('sha256') or ''}")

            def failed(error):
                dialog.ok_button.setEnabled(True)
                ctx.error(error)
            lib(ctx, "export", body, lambda started: run_job(ctx, dialog, started, done, slot, failed), failed,
                owner=dialog)
        dialog.box.accepted.connect(save)
        dialog.finished.connect(lambda _: password.clear())
        review()
        dialog.exec()
    lib(ctx, "status", {}, show, get=True)


# --- restore -----------------------------------------------------------------------------------------------------------

def restore_dialog(ctx: Context, parent, refresh) -> None:
    dialog = Dialog(parent, ctx.lt("restore"), width=600)
    form = dialog.form()
    path, path_box = path_row(ctx, dialog, ctx.lt("archivePath"), file=True)
    password = QLineEdit()
    password.setEchoMode(QLineEdit.EchoMode.Password)
    form.addRow(ctx.lt("archivePath"), path_box)
    form.addRow(ctx.lt("password"), password)
    out = Scroll(dialog, margins=0)
    out.setMinimumHeight(160)
    dialog.body.addWidget(out, 1)
    dialog.buttons(ctx.lt("inspect"))
    dialog.box.accepted.disconnect()

    def inspected(plan, local):
        out.clear()
        password.clear()
        if plan.get("protected"):
            out.add(label(ctx.lt("protectedArchive")))
            password.setFocus()
            return
        out.add(label(" · ".join(f"{ctx.lt('count_' + k)}: {v}" for k, v in (plan.get("counts") or {}).items() if v)))
        if plan.get("already_restored"):
            out.add(label(ctx.lt("repeated"), muted=True))
        maps = []
        for ap in (plan.get("tree") or {}).get("projects") or []:
            same = next((p["id"] for p in local if p.get("title") == ap.get("name")), "")
            choice = combo([("", ctx.lt("asNew"))] + [(p["id"], p.get("title")) for p in local], same)
            maps.append((ap, choice))
            out.add(row(label(f"{ctx.lt('mapTo')}: {ap.get('name')}", wrap=False), choice))
        choices = []
        if plan.get("conflicts"):
            out.add(label(ctx.lt("conflicts"), bold=True))
        for c in plan.get("conflicts") or []:
            choice = combo([("keep_local", ctx.lt("keepLocal")), ("keep_both", ctx.lt("keepBoth")),
                            ("add_revision", ctx.lt("addRevision"))], "keep_local")
            choices.append((c, choice))
            out.add(row(label(c.get("title") or c.get("id"), wrap=False), choice))

        def restore_now():
            body = {"stage": plan["stage"], "conflicts": {c["id"]: s.currentData() for c, s in choices},
                    "projects": {ap["id"]: s.currentData() for ap, s in maps if s.currentData()}}

            def done(r):
                out.clear()
                out.add(label(ctx.lt("repeated") if r.get("repeated") else
                              f"{ctx.lt('done')}: +{r.get('added', 0)} · {ctx.lt('versions')} {r.get('revised') or 0} · "
                              f"{ctx.lt('skipped')} {r.get('skipped') or 0}"))
                if not r.get("repeated"):
                    out.add(row(button(ctx.lt("rollback"), lambda: lib(
                        ctx, "rollback", {"restore": r["restore"]},
                        lambda b: (ctx.toast(f"{ctx.lt('done')}: −{b.get('removed', 0)}"), refresh())))))
                out.finish()
                refresh()
            lib(ctx, "restore", body, done, owner=dialog)
        out.add(row(button(ctx.lt("restoreNow"), restore_now, primary=True)))
        out.finish()

    def inspect():
        body = {"path": path.text().strip()}
        if password.text():
            body["password"] = password.text()
        lib(ctx, "inspect", body, lambda plan: lib(
            ctx, "tree", {"view": "project"},
            lambda t: inspected(plan, [n for n in t.get("nodes") or [] if n.get("kind") == "project"]),
            owner=dialog, get=True), owner=dialog)
    dialog.box.accepted.connect(inspect)
    dialog.finished.connect(lambda _: password.clear())
    dialog.exec()


# --- continue and Open in -------------------------------------------------------------------------------------------

def build_packet(ctx: Context, scope: dict, next_step: str, done, owner) -> None:
    lib(ctx, "select", {"scope": scope}, lambda sel: lib(
        ctx, "packet", {"selection": sel["token"], "digest": sel["digest"], "next": next_step}, done, owner=owner),
        owner=owner)


def packet_summary(ctx: Context, p: dict) -> QWidget:
    outline = QPlainTextEdit(p.get("outline") or "")
    outline.setReadOnly(True)
    outline.setFont(mono_font())
    outline.setMaximumHeight(200)
    size = p.get("size") or {}
    parts = [label(ctx.lt("sizeHint", bytes=size.get("bytes"), tokens=size.get("tokens")), muted=True)]
    if size.get("too_large"):
        parts.append(label(ctx.lt("tooLarge")))
    parts.append(outline)
    from .desktop_widgets import column
    return column(*parts, spacing=4)


def continue_dialog(ctx: Context, parent, scope: dict) -> None:
    def show(tree):
        projects = tree.get("projects") or []
        dialog = Dialog(parent, ctx.lt("continueHere"), width=600)
        form = dialog.form()
        step = QPlainTextEdit()
        step.setFixedHeight(80)
        project = combo([(p["id"], p["name"]) for p in projects])
        form.addRow(ctx.lt("next"), step)
        form.addRow(ctx.lt("project"), project)
        order = [a for a in (ctx.meta.get("order") or ["claude", "codex"]) if not ctx.meta or found(ctx, a)]
        boxes = []
        holder = QWidget()
        hl = QVBoxLayout(holder)
        hl.setContentsMargins(0, 0, 0, 0)
        for i, a in enumerate(order):
            box = QCheckBox(who(ctx, a))
            box.setChecked(i < 2)
            boxes.append((a, box))
            hl.addWidget(box)
        form.addRow(ctx.lt("participants"), holder)
        dialog.body.addWidget(label(ctx.lt("noSend"), muted=True))
        out = QVBoxLayout()
        dialog.body.addLayout(out)
        dialog.buttons(ctx.lt("build"))
        dialog.box.accepted.disconnect()

        def built(p):
            while out.count():
                widget = out.takeAt(0).widget()
                if widget:
                    widget.deleteLater()
            out.addWidget(packet_summary(ctx, p))
            if (p.get("size") or {}).get("too_large"):
                return

            def create():
                chosen = [a for a, b in boxes if b.isChecked()]
                if not chosen:
                    ctx.toast(ctx.lt("pickParticipants"))
                    return

                def opened(r):
                    dialog.accept()
                    chats = next((s for s in ctx.window.sections if s.key == "chats"), None)
                    if chats:
                        chats.open_chat(r["chat"])
                lib(ctx, "continue", {"packet": p["token"], "digest": p["digest"], "project": project.currentData(),
                                      "members": chosen}, opened, owner=dialog)
            out.addWidget(row(button(ctx.lt("create"), create, primary=True)))
        dialog.box.accepted.connect(lambda: build_packet(ctx, scope, step.toPlainText(), built, dialog))
        dialog.exec()
    ctx.call("/api/tree", {}, show, method="GET")


def open_in_dialog(ctx: Context, parent, conversations: list) -> None:
    dialog = Dialog(parent, ctx.lt("openIn"), width=620)
    form = dialog.form()
    destination = combo(DESTINATIONS, "codex")
    step = QPlainTextEdit()
    step.setFixedHeight(70)
    form.addRow(ctx.lt("destination"), destination)
    form.addRow(ctx.lt("next"), step)
    out = Scroll(dialog, margins=0)
    out.setMinimumHeight(200)
    dialog.body.addWidget(out, 1)
    dialog.buttons(ctx.lt("review"))
    dialog.box.accepted.disconnect()

    def launch_view(prepared, packet):
        def opened(result):
            out.clear()
            if result.get("state") == "manual":
                out.add(label(ctx.lt("manual")))
                command = QPlainTextEdit(result.get("command") or "")
                command.setReadOnly(True)
                command.setFont(mono_font())
                command.setMaximumHeight(90)
                out.add(command)
            if prepared.get("packet_file"):
                out.add(label(ctx.lt("packetFile") + " " + prepared["packet_file"], selectable=True))
            if packet:
                out.add(row(button(ctx.lt("copyText"), lambda: lib(
                    ctx, "packet-text", {"packet": packet["token"], "digest": packet["digest"]},
                    lambda r: copy_text(ctx, r["text"]), get=True))))
            out.add(row(button(ctx.lt("opened"), lambda: lib(ctx, "open-step", {"launch": prepared["launch"],
                                                                                "action": "confirm"},
                                                             lambda r: ctx.toast(ctx.lt("done"))), primary=True),
                        button(ctx.lt("cancel"), lambda: lib(ctx, "open-step", {"launch": prepared["launch"],
                                                                                "action": "cancel"},
                                                             lambda r: out.clear()))))
            out.finish()
        lib(ctx, "open", {"launch": prepared["launch"]}, opened, owner=dialog)

    def prepare(option):
        dest = destination.currentData()
        if option["result"] != "context":
            lib(ctx, "open-prepare", {"conversations": conversations, "destination": dest, "result": option["result"]},
                lambda prepared: launch_view(prepared, None), owner=dialog)
            return

        def with_packet(p):
            if (p.get("size") or {}).get("too_large"):
                out.clear()
                out.add(packet_summary(ctx, p))
                out.finish()
                return

            def prepared_context(prepared):
                out.clear()
                out.add(packet_summary(ctx, p))
                buttons = [button(ctx.lt("open"), lambda: launch_view(prepared, p), primary=True)]
                if option.get("send"):
                    buttons.append(button(ctx.lt("sendFirst"), lambda: send_first(prepared, p)))
                out.add(row(*buttons))
                out.finish()
            lib(ctx, "open-prepare", {"conversations": conversations, "destination": dest, "result": "context",
                                      "packet": p["token"], "digest": p["digest"]}, prepared_context, owner=dialog)
        build_packet(ctx, {"conversations": conversations}, step.toPlainText(), with_packet, dialog)

    def send_first(prepared, p):
        out.clear()
        warn = label(ctx.lt("sendWarn"))
        warn.setStyleSheet("color: #c62828")
        out.add(warn)
        # Invisible and direction-changing characters shown as ⟦U+xxxx⟧: the owner approves exactly what is sent.
        text = QPlainTextEdit(visible_controls(p.get("text") or ""))
        text.setReadOnly(True)
        text.setMinimumHeight(180)
        out.add(text)

        def approve():  # the owner approves after reading the exact text above, as on the page
            send.setEnabled(False)  # one paid request per click; the page disables its button the same way

            def sent(result):
                if result.get("state") == "conversation_verified":
                    launch_view(prepared, None)
                    return
                out.clear()
                out.add(label(ctx.lt("uncertain")))
                native = QLineEdit()
                out.add(row(label(ctx.lt("reconcile"), wrap=False), native))
                out.add(row(button(ctx.lt("save"), lambda: lib(ctx, "open-step", {
                    "launch": prepared["launch"], "action": "reconcile", "native": native.text().strip() or None},
                    lambda r: ctx.toast(ctx.lt("done"))))))
                out.finish()
            lib(ctx, "open-send", {"launch": prepared["launch"], "packet": p["token"], "digest": p["digest"],
                                   "approved": p["digest"]}, sent, lambda e: (send.setEnabled(True), ctx.error(e)),
                owner=dialog)
        send = button(ctx.lt("approveSend"), approve, primary=True)
        out.add(row(send))
        out.finish()

    def review():
        def show(result):
            out.clear()
            for option in result.get("options") or []:
                parts = [label(ctx.lt(option["result"]), bold=True)]
                if option.get("available"):
                    parts.append(row(button(ctx.lt("prepare"), lambda o=option: prepare(o), primary=True)))
                else:
                    parts.append(label(ctx.lt(option.get("reason") or ""), muted=True))
                out.add(card(*parts))
            out.finish()
        lib(ctx, "open-options", {"conversations": conversations, "destination": destination.currentData()}, show,
            owner=dialog)
    dialog.box.accepted.connect(review)
    dialog.exec()
