"""Team records in the desktop window: local checkpoints (capture, inspect, migrate, delete), the encrypted backup
in the page's format, restore from a backup, team memory and a working copy from a checkpoint snapshot. Same routes
and previews as web/team-records.js."""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

from PySide6.QtWidgets import QLineEdit, QWidget

from .desktop_chat_tools import save_bytes
from .desktop_participants import component_offer
from .desktop_team_tools import (Number, Sheet, box, fold, grid, json_view, labeled, line_of, note, pre, select,
                                 text_area, text_block, text_field, tick, when_text)
from .desktop_widgets import Context, button, label, pick_file, row

BACKUP_MAGIC = b"TablerondBackup1"
BACKUP_LIMIT = 16 * 1024 * 1024


def _cipher():
    from . import library_crypto
    return library_crypto._backend()  # the reviewed AES-GCM implementation, or None


def encrypt_record(content: str, password: str) -> bytes:
    """The page's backup format: magic | salt | iv | AES-GCM(ciphertext and tag), magic as associated data, key from
    PBKDF2-SHA256 with 600 000 rounds. A file made by either client opens in the other."""
    cipher = _cipher()
    if cipher is None:
        raise ValueError("archiveCrypto")
    if len(password) < 12:
        raise ValueError("archivePassword")
    message = content.encode("utf-8")
    if len(message) > BACKUP_LIMIT:
        raise ValueError("wsSize")
    salt, iv = os.urandom(16), os.urandom(12)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600000, 32)
    return BACKUP_MAGIC + salt + iv + cipher(key).encrypt(iv, message, BACKUP_MAGIC)


def decrypt_record(source: bytes, password: str) -> dict:
    cipher = _cipher()
    if cipher is None:
        raise ValueError("archiveCrypto")
    if len(source) > BACKUP_LIMIT + 60 or len(source) <= 60 or source[:16] != BACKUP_MAGIC:
        raise ValueError("archiveInvalid")
    if len(password) < 12:
        raise ValueError("archivePassword")
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), source[16:32], 600000, 32)
    try:
        data = cipher(key).decrypt(source[32:44], source[44:], BACKUP_MAGIC)
        content = data.decode("utf-8")
        if json.loads(content).get("format") != 1:
            raise ValueError
    except Exception:  # noqa: BLE001 — wrong password and damage look the same on purpose
        raise ValueError("archiveInvalid") from None
    return {"content": content, "fingerprint": hashlib.sha256(data).hexdigest()}


def password_field() -> QLineEdit:
    field = QLineEdit()
    field.setEchoMode(QLineEdit.EchoMode.Password)
    return field


def archive_export(ctx: Context, parent, content: str) -> None:
    password, repeat = password_field(), password_field()
    sheet = Sheet(ctx, parent, ctx.tt("archiveBackup"), note(ctx.tt("archiveCryptoHint")),
                  labeled(ctx.tt("archivePassword"), password), labeled(ctx.tt("archiveRepeat"), repeat),
                  width=480, height=340)
    if _cipher() is None:
        sheet.add(note(ctx.dt("team.backupNeeds"), True), component_offer(ctx, "encryption", "needEncryption", sheet))

    def save(b):
        if password.text() != repeat.text():
            raise ValueError("archiveMismatch")
        secret = password.text()
        password.clear()
        repeat.clear()
        b.setEnabled(False)

        def sealed(blob):
            sheet.close()
            save_bytes(ctx, parent, "Tablerond-%d.trbackup" % int(time.time() * 1000), blob)
        ctx.run(lambda: encrypt_record(content, secret), sealed, lambda e: (b.setEnabled(True), sheet.fail(e)),
                owner=sheet)
    sheet.add(sheet.action(ctx.tt("archiveBackup"), save, primary=True))


def archive_summary(ctx: Context, record: dict) -> QWidget:
    data = json.loads(record["content"])
    parts = [text_block(str(data.get("name")) + " · " + str(data.get("run"))), text_block(record["fingerprint"])]
    for key, value in data["sections"].items():
        if key == "artifacts" and isinstance(value, list):
            value = [{k: v for k, v in item.items() if k != "data"} for item in value]
        parts.append(fold(ctx.tt("archive_" + key), json_view(value)))
    return box(parts)


def team_archives(ctx: Context, parent, state: dict | None, use_template=None) -> None:
    """Local checkpoints: capture (exact preview first), inspect, back up encrypted, restore, migrate, delete."""
    tt = ctx.tt
    sheet = Sheet(ctx, parent, tt("archiveTitle"), height=600)
    listing = box()

    def load():
        def shown(records):
            layout = listing.layout()
            while layout.count():
                item = layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            for item in records["items"]:
                if item.get("status") == "damaged":
                    layout.addWidget(note(tt("damaged") + " · " + item["id"], True))
                    continue
                layout.addWidget(row(button(item["name"] + " · " + when_text(ctx, item["created"]) + " · " +
                                            str(item["size"]) + " B", lambda i=item: inspect(i))))
        sheet.call("archives", {}, shown, get=True)

    def inspect(item):
        def opened(record):
            detail = Sheet(ctx, sheet, tt("archiveInspect"), note(tt("archivePaused")),
                           text_block(tt("archiveVerified") + " · " + str(record.get("verified"))),
                           archive_summary(ctx, record))
            detail.add(row(button(tt("archiveBackup"), lambda: archive_export(ctx, detail, record["content"]))))
            if use_template and "roster" in item.get("sections", []) and "brief" in item.get("sections", []):
                def template(b):
                    def got(draft):
                        detail.close()
                        sheet.close()
                        use_template(draft)
                    detail.call("archive-template", {"id": item["id"]}, got, sender=b)
                detail.add(row(detail.action(tt("archiveUse"), template)))

            def migrate(b):
                detail.call("migrate", {"id": item["id"], "fingerprint": record["fingerprint"]},
                            lambda _r: (detail.close(), load()), sender=b)

            def purge(b):
                def planned(plan):
                    token = plan.pop("token", None)
                    check = Sheet(ctx, detail, tt("archiveDelete"), note(tt("archiveRemoveHint"), True), json_view(plan))
                    check.add(check.action(tt("archiveDelete"), lambda b2: check.call(
                        "purge", {"token": token}, lambda _r: (check.close(), detail.close(), load()), sender=b2),
                        danger=True))
                detail.call("purge-preview", {"id": item["id"]}, planned, sender=b)
            detail.add(line_of(detail.action(tt("archiveMigrate"), migrate),
                               detail.action(tt("archiveDelete"), purge, danger=True)))
        sheet.call("inspect", {"id": item["id"], "test": True}, opened)
    if state and not state["run"].get("active"):
        sections = [(k, tick(tt("archive_" + k), True)) for k in
                    ("roster", "brief", "memory", "skills", "history", "snapshots", "artifacts")]

        def capture(b):
            data = {"id": state["id"], "revision": state["revision"], "run": state["run"]["id"],
                    "sections": [k for k, t in sections if t.isChecked()]}

            def captured(record):
                dlg = Sheet(ctx, sheet, tt("archiveCapture"), note(tt("archiveHint"), True),
                            text_block(str(record["size"]) + " B"), archive_summary(ctx, record))
                dlg.add(line_of(dlg.action(tt("archiveSave"), lambda b2: dlg.call(
                    "checkpoint", {**data, "fingerprint": record["fingerprint"]}, lambda _r: (dlg.close(), load()),
                    sender=b2), primary=True),
                    button(tt("archiveBackup"), lambda: archive_export(ctx, dlg, record["content"]))))
            sheet.call("capture", data, captured, sender=b)
        sheet.add(label(tt("archiveCapture"), bold=True), grid(*[t for _, t in sections]),
                  row(sheet.action(tt("preview"), capture)))
    chosen = {"path": ""}
    file_label = label("—", muted=True)
    password = password_field()

    def browse():
        path = pick_file(sheet, tt("archiveRestore"), "", "Tablerond backup (*.trbackup)")
        if path:
            chosen["path"] = path
            file_label.setText(Path(path).name)

    def restore(b):
        if not chosen["path"]:
            raise ValueError("archiveInvalid")
        secret = password.text()
        password.clear()
        b.setEnabled(False)

        def opened(record):
            b.setEnabled(True)
            check = Sheet(ctx, sheet, tt("archiveRestore"), note(tt("archivePaused"), True), archive_summary(ctx, record))
            check.add(check.action(tt("archiveRestore"), lambda b2: check.call(
                "restore", record, lambda _r: (check.close(), load()), sender=b2), primary=True))
        ctx.run(lambda: decrypt_record(Path(chosen["path"]).read_bytes(), secret), opened,
                lambda e: (b.setEnabled(True), sheet.fail(e)), owner=sheet)
    restore_parts = [line_of(button(ctx.lt("browse"), browse), file_label), labeled(tt("archivePassword"), password),
                     row(sheet.action(tt("preview"), restore))]
    if _cipher() is None:
        restore_parts.insert(0, component_offer(ctx, "encryption", "needEncryption", sheet))
    sheet.add(fold(tt("archiveRestore"), restore_parts), label(tt("archiveInspect"), bold=True), listing)
    load()


def team_memory(ctx: Context, parent, state: dict, refresh) -> None:
    tt = ctx.tt
    run = state["run"]
    closed = run["status"] in ("accepted", "stopped")
    items = [m for m in run.get("memory") or [] if not m.get("deleted")]
    sheet = Sheet(ctx, parent, tt("memoryTitle"), note(tt("memoryClosed" if closed else "memoryHint"), True),
                  text_block(state["id"] + " / " + run["id"]))

    def preview(data, sender=None, after=None):
        def planned(plan):
            token = plan.pop("token", None)
            check = Sheet(ctx, sheet, tt("preview"), note(tt("memoryClosed" if closed else "memoryHint"), True),
                          json_view(plan))
            if plan.get("remove"):
                check.add(note(tt("memoryRetained"), True))
            check.add(check.action(tt("amendConfirm"), lambda b2: check.call(
                "memory", {"token": token}, lambda _r: (check.close(), sheet.close(), refresh()), sender=b2),
                primary=True))
            if after:
                after()
        sheet.call("memory-preview", {"id": state["id"], "target": run["id"], "revision": state["revision"], **data},
                   planned, sender=sender)

    def choices(names, value=None):
        return select([(k, tt("mem_" + k)) for k in names], value or names[0])

    def editor(item=None):
        item = item or {}
        kind = choices(["decision", "fact", "hypothesis", "failure", "skill", "issue"], item.get("kind"))
        target = choices(["team", "project", "group", "participant"], item.get("scope"))
        seat = select([(k, k) for k in run["seats"]], item.get("seat"))
        confidence = choices(["low", "medium", "high"], item.get("confidence"))
        text, evidence = text_area(item.get("text", ""), 3), text_area(item.get("evidence", ""), 2)
        conditions = text_area(item.get("conditions", ""), 2)
        days = Number(None, 36500)

        def update():
            seat.setEnabled(target.currentData() not in ("team", "project"))
        target.currentIndexChanged.connect(lambda _i: update())
        update()
        dlg = Sheet(ctx, sheet, tt("memoryTitle"),
                    grid(labeled(tt("memoryKind"), kind), labeled(tt("memoryScope"), target),
                         labeled(tt("roster"), seat)),
                    labeled(tt("memoryText"), text), labeled(tt("memorySource"), evidence),
                    labeled(tt("memoryConditions"), conditions),
                    grid(labeled(tt("memoryConfidence"), confidence), labeled(tt("memoryDays"), days), columns=2))

        def go(b):
            ttl = days.maybe()
            entry = {"kind": kind.currentData(), "scope": target.currentData(),
                     "seat": "" if not seat.isEnabled() else seat.currentData(), "confidence": confidence.currentData(),
                     "text": text.toPlainText(), "evidence": evidence.toPlainText(),
                     "conditions": conditions.toPlainText(),
                     "expires": int(time.time()) + ttl * 86400 if ttl else item.get("expires")}
            preview({"action": "replace" if item else "add", "key": item.get("id"), "entry": entry}, b, dlg.close)
        dlg.add(dlg.action(tt("preview"), go, primary=True))
    if not closed:
        sheet.add(row(button(tt("add"), lambda: editor(None), primary=True)))
    for item in items:
        sheet.add(fold(tt("mem_" + item["kind"]) + " · " + item["text"][:90], json_view(item), line_of(
            not closed and button(tt("memoryEdit"), lambda i=item: editor(i)),
            button(tt("memoryDelete"), lambda i=item: preview({"action": "delete", "key": i["id"]}), danger=True))))
    for entry in run.get("disputes") or []:
        if not entry.get("resolved"):
            sheet.add(note(tt("memoryDisputeHelp"), True), json_view(entry))
    if closed:
        return
    if len(items) > 1:
        labels = [(m["id"], m["text"][:70] + " · " + m["id"][-6:]) for m in items]
        left, right = select(labels, items[0]["id"]), select(labels, items[1]["id"])
        sheet.add(fold(tt("memoryDispute"), note(tt("memoryDisputeHelp")), line_of(left, right, button(
            tt("preview"), lambda: preview({"action": "dispute", "key": left.currentData(),
                                            "other": right.currentData()})))))
    source, other, key = text_field(), text_field(), text_field()
    scope = choices(["team", "project", "group", "participant"])
    sheet.add(fold(tt("memoryImport"), labeled(tt("teams") + " ID", source), labeled(tt("runs") + " ID", other),
                   labeled("ID", key), row(button(tt("preview"), lambda: preview(
                       {"action": "import", "source": source.text().strip(), "run": other.text().strip(),
                        "key": key.text().strip()})))),
              line_of(labeled(tt("memoryScope"), scope),
                      button(tt("memoryClear"), lambda: preview({"action": "clear", "scope": scope.currentData()}),
                             danger=True)))


def rebind_archive(ctx: Context, parent, binding: dict, show) -> None:
    """A working copy from a checkpoint's snapshot: pick the archive and snapshot, review the exact plan, create."""
    tt = ctx.tt
    sheet = Sheet(ctx, parent, tt("archiveBind"), note(tt("archiveRebindHint"), True))

    def preview(data):
        def planned(plan):
            check = Sheet(ctx, sheet, tt("archiveBind"), note(tt("archiveRebindHint"), True),
                          text_block(plan["plan"].get("source", "")),
                          plan.get("changed") and note(tt("wsOwnerChanges") + " · " + ", ".join(plan["changed"]), True),
                          fold(tt("wsManifest"), json_view(plan["plan"])),
                          pre(plan["page"].get("content") or tt("wsUnchanged"), lines=24))
            if plan.get("cursor"):
                check.add(row(button(tt("more"), lambda: (preview({"cursor": plan["cursor"]}), check.close()))))
            if plan.get("token"):
                check.add(check.action(tt("wsCreate"), lambda b: check.call(
                    "rebind", {"token": plan["token"]}, lambda out: (check.close(), sheet.close(), show(out["id"])),
                    sender=b), primary=True))
        sheet.call("rebind-preview", data, planned)

    def pick(item):
        def opened(archive):
            rows_ = json.loads(archive["content"])["sections"].get("snapshots") or []
            sheet.replace(note(tt("archiveRebindHint"), True))
            if not rows_:
                sheet.add(note(tt("archiveEmpty")))
            for r in rows_:
                sheet.add(row(button(r["id"] + " · " + str(r["version"]), lambda r=r: preview(
                    {"binding": binding, "id": item["id"], "workspace": r["id"], "version": r["version"]}))))
        sheet.call("inspect", {"id": item["id"]}, opened)

    def listed(records):
        matches = [r for r in records["items"] if "snapshots" in (r.get("sections") or [])]
        if not matches:
            sheet.add(note(tt("archiveEmpty")))
        for item in matches:
            sheet.add(row(button(item["name"] + " · " + item["id"], lambda i=item: pick(i))))
    sheet.call("archives", {}, listed, get=True)
