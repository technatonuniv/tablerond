"""Fixed-source, opt-in CLI metadata checks. This module never executes or changes a CLI."""
from __future__ import annotations

import hashlib
import http.client
import json
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from . import config, network, safeio
from .cli_versions import NOTES, PACKAGES, TAGS, order, stamp
from .clis import AGENT_INFO, AGENTS_REV, DETECTED, STATE_LOCK
from .registry import cli_ids

DAY = 86400
LIMIT = 128 * 1024
_LOCK = threading.RLock()
SAMPLE = {"codex": {"stable": "1.5.0", "preview": "1.6.0-alpha.1"},
          "claude": {"stable": "2.0.0", "latest": "2.0.1"},
          "gemini": {"stable": "1.0.0", "preview": "1.1.0-preview.1"}}


def source(product):
    return "https://registry.npmjs.org/-/package/" + PACKAGES[product].replace("/", "%2F") + "/dist-tags"


def parse(product, raw):
    def unique(pairs):
        if len(pairs) != len(dict(pairs)):
            raise ValueError("duplicate metadata")
        return dict(pairs)

    if len(raw) > LIMIT:
        raise ValueError("release metadata too large")
    tags = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    if not isinstance(tags, dict):
        raise ValueError("invalid release metadata")
    versions = {}
    for channel, tag in TAGS[product].items():
        if tag not in tags and channel != "stable":
            continue
        version = tags.get(tag)
        key = order(version)
        if not key or key[3] == (channel == "preview"):
            raise ValueError("invalid release version")
        versions[channel] = version
    return versions


def fetch(product):
    url = urlsplit(source(product))
    deadline = time.monotonic() + 8
    conn = network.public_connection(url, deadline)
    try:
        # A trickling response must not extend the total deadline.
        timer = threading.Timer(network.remaining(deadline), network.interrupt, (conn.sock,))
        timer.daemon = True
        timer.start()
        try:
            conn.request("GET", url.path, headers={"Accept": "application/json", "Connection": "close"})
            with conn.getresponse() as response:
                if response.status != 200 or response.getheader("Content-Encoding", "identity") != "identity":
                    raise ValueError("release metadata unavailable")
                raw = response.read(LIMIT + 1)
                if response.length:
                    raise ValueError("truncated release metadata")
                return parse(product, raw)
        finally:
            timer.cancel()
    finally:
        conn.close()


def installations(demo):
    with STATE_LOCK:
        snapshot = [(name, AGENT_INFO.get(name, {})) for name in cli_ids()]
    rows = []
    for name, info in snapshot:
        candidates = info.get("candidates", [])
        if demo and name in ("codex", "claude"):
            candidates = [dict(exe="", distribution=name, version="1.2.0" if name == "codex" else "2.0.0")]
            if name == "codex":
                candidates.extend([dict(exe="sample-2", distribution=name, version="1.4.0"),
                                   dict(exe="sample-3", distribution="desktop", version="1.8.0")])
        if not candidates:
            candidates = [dict(exe=info.get("exe", ""), version=info.get("version"))]
        for c in candidates:
            exe, product = c["exe"], c.get("distribution", "")
            selected = exe == (info.get("exe") or "")
            if not selected and not c.get("version"):
                continue
            changed = not demo and bool(c.get("stamp") and c["stamp"] != stamp(Path(exe)))
            if product not in NOTES or not demo and not c.get("stamp"):
                product = ""
            ident = hashlib.sha256((product + "\0" + (exe or name)).encode()).hexdigest()[:24]
            rows.append(dict(id=ident, agent=name, selected=selected, exe=exe, installed=c.get("version"),
                             changed=changed, distribution=product, notes=NOTES.get(product, ""),
                             source=source(product) if product in PACKAGES else ""))
    return rows


def _defaults():
    return dict(format=1, automatic=False, channels={}, releases={}, notified={})


def _read(path):
    try:
        data = safeio.load_json(safeio.read_bytes(path, 512000))
    except FileNotFoundError:
        return _defaults()
    if (not isinstance(data, dict) or data.keys() != _defaults().keys() or data["format"] != 1
            or type(data["automatic"]) is not bool or
            not all(isinstance(data[k], dict) for k in ("channels", "releases", "notified"))):
        raise ValueError("invalid CLI metadata cache")
    for product, channel in data["channels"].items():
        if channel not in TAGS.get(product, {}):
            raise ValueError("invalid update channel")
    for product, record in data["releases"].items():
        if (product not in PACKAGES or not isinstance(record, dict)
                or not isinstance(record.get("versions", {}), dict)
                or any(k not in TAGS[product] or not order(v) for k, v in record.get("versions", {}).items())
                or any(type(record.get(k, 0)) is not int or record.get(k, 0) < 0
                       for k in ("checked", "failed", "busy", "retry", "failures"))):
            raise ValueError("invalid release record")
    return data


class Updates:
    def __init__(self, *, demo=False, now=time.time):
        self.demo, self.now = demo, now
        self.root = config.storage()
        self.sample = _defaults()
        self.stop = threading.Event()
        self.wake = threading.Event()
        self.alerts = []
        self.pending = set()

    def _edit(self, apply=None):
        with _LOCK:
            if self.demo:
                if apply:
                    apply(self.sample)
                return self.sample
            path = self.root / "cli-updates.json"
            if not apply and not path.exists():
                return _defaults()
            with safeio.data_lock(self.root / "cli-updates.lock"):
                data = _read(path)
                if not apply:
                    return data
                apply(data)
                config.write_json(path, data, root=self.root)
                return data

    def status(self):
        data = self._edit()
        rows = installations(self.demo)
        now = int(self.now())
        for row in rows:
            product = row["distribution"]
            channel = data["channels"].get(product, "stable")
            record = data["releases"].get(product, {})
            latest = record.get("versions", {}).get(channel)
            checked, failed = record.get("checked", 0), record.get("failed", 0)
            installed = order(row["installed"])
            local = [r["installed"] for r in rows if product and r["distribution"] == product
                     and not r["changed"] and order(r["installed"]) and installed and
                     order(r["installed"])[3] == installed[3] and order(r["installed"]) > installed]
            newer = max(local, key=order, default=None)
            if row["changed"] or not installed:
                state = "unknown"
            elif product not in PACKAGES:
                state = "unsupported"
            elif not latest:
                state = "unsupported" if checked else "unknown"
            elif installed < order(latest):
                state = "update"
            elif installed > order(latest):
                state = "ahead"
            else:
                state = "current"
            row.update(status=state, channel=channel, channels=list(TAGS.get(product, {})), latest=latest,
                       checked=checked, local=newer, failed=bool(failed), retry=record.get("retry", 0),
                       stale=bool(failed or checked and not 0 <= now - checked < DAY),
                       busy=now < record.get("busy", 0) or product in self.pending)
        return dict(automatic=data["automatic"], demo=self.demo, rows=rows)

    def preferences(self, data):
        if set(data) == {"automatic"} and type(data["automatic"]) is bool:
            self._edit(lambda d: d.update(automatic=data["automatic"]))
            self.wake.set()
        elif set(data) == {"product", "channel"} and data["channel"] in TAGS.get(data["product"], {}):
            self._edit(lambda d: d["channels"].update({data["product"]: data["channel"]}))
        else:
            raise ValueError("invalid update preference")
        with STATE_LOCK:
            AGENTS_REV[0] += 1
        return self.status()

    def refresh(self, data):
        if set(data) != {"id"} or not isinstance(data["id"], str):
            raise ValueError("invalid update selection")
        rows = self.status()["rows"]
        products = {r["distribution"] for r in rows if (not data["id"] or r["id"] == data["id"])
                    and r["distribution"] in PACKAGES and not r["changed"]}
        if data["id"] and not products:
            raise ValueError("unsupported installation")
        self._schedule(products, True)
        return self.status()

    def _schedule(self, products, manual):
        with _LOCK:
            for product in products - self.pending:
                self.pending.add(product)
                threading.Thread(target=self._worker, args=(product, manual), daemon=True).start()

    def _worker(self, product, manual):
        try:
            self.check(product, manual=manual)
        except (ValueError, OSError, TypeError, RecursionError):
            pass  # A cache problem cannot block discovery, preflight or chat work.
        finally:
            with _LOCK:
                self.pending.discard(product)
            with STATE_LOCK:
                AGENTS_REV[0] += 1

    def check(self, product, *, manual=False):
        now = int(self.now())
        if product not in PACKAGES or self.stop.is_set():
            return False

        def reserve(data):
            entry = data["releases"].setdefault(product, {})
            if (not manual and (not data["automatic"] or
                    (entry.get("checked") and not entry.get("failed") and 0 <= now - entry["checked"] < DAY))
                    or now < max(entry.get("busy", 0), entry.get("retry", 0))):
                raise _Skip
            entry["busy"] = now + 30

        try:
            self._edit(reserve)
        except _Skip:
            return False
        try:
            releases = SAMPLE[product] if self.demo else fetch(product)
        except (ValueError, OSError, http.client.HTTPException, RecursionError):
            releases = None
        rows = installations(self.demo)
        finished = int(self.now())
        notices = []

        def finish(data):
            entry = data["releases"].get(product, {})
            if entry.get("busy") != now + 30:
                return
            entry.pop("busy")
            if not releases:
                failures = min(entry.get("failures", 0) + 1, 8)
                entry.update(failed=finished, failures=failures, retry=finished + 60 * 2 ** (failures - 1))
                return
            entry.clear()
            entry.update(checked=finished, versions=releases)
            channel = data["channels"].get(product, "stable")
            latest = releases.get(channel)
            for row in rows:
                if (row["distribution"] != product or row["changed"] or not order(latest)
                        or not order(row["installed"]) or order(row["installed"]) >= order(latest)):
                    continue
                key = row["id"] + "-" + channel
                if data["notified"].get(key) != latest:
                    data["notified"][key] = latest
                    notices.append(dict(agent=row["agent"], latest=latest))
            while len(data["notified"]) > 1024:
                data["notified"].pop(next(iter(data["notified"])))

        self._edit(finish)
        with _LOCK:
            self.alerts.extend(notices)
        return True

    def take_alerts(self):
        with _LOCK:
            alerts, self.alerts = self.alerts, []
            return alerts

    def automatic(self):
        while not self.stop.is_set():
            try:
                if DETECTED.is_set() and self._edit()["automatic"]:
                    products = {r["distribution"] for r in self.status()["rows"]
                                if r["distribution"] in PACKAGES and not r["changed"] and
                                (not r["checked"] or r["stale"]) and not r["busy"] and r["retry"] <= self.now()}
                    self._schedule(products, False)
            except (OSError, ValueError, TypeError, RecursionError):
                pass
            self.wake.wait(60 if DETECTED.is_set() else 1)
            self.wake.clear()

    def close(self):
        self.stop.set()
        self.wake.set()


class _Skip(Exception):
    """Another server owns the check, or the successful cache/backoff is still fresh."""
