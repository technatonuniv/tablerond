"""Library performance run (docs/CHAT_EXCHANGE.md §15, docs/PERFORMANCE.md).

Builds synthetic histories in a scratch folder: Tablerond projects with many conversations and messages, a
deep folder tree, and one large Codex transcript (plain and Zstandard), then drives the same handlers as the
page and the window and prints the timings as JSON. Nothing here calls a model or reads a real history.

    python tools/bench_library.py WORK_FOLDER [--conversations 10000] [--messages 1000000] [--depth 1000]
                                  [--transcript-mib 350] [--runs 30]

`measure` runs again in a new process on the same catalogue for cold-process timings (the operating
system's file cache stays warm; a truly cold disk needs a reboot and is not attempted here).
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

WORDS = ("parser storage writer index queue thread cache schema migration backup restore export search "
         "graph decision review branch commit release window library source mirror snapshot folder project "
         "token budget limit retry cancel progress archive vector meaning exact title message").split()


def peak_memory_mib() -> float:
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                (n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                               "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                                               "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        kernel32, psapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
        return counters.PeakWorkingSetSize / 2**20
    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / 2**20 if sys.platform == "darwin" else peak / 1024


def folder_mib(path: Path) -> float:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) / 2**20


SYLLABLES = "ka lo mi ne ru sa to vi de pa or an el is un ter pro con ver str im ex ad ment tion ing".split()
_VOCAB: list[str] = []


def vocabulary(rng: random.Random) -> list[str]:
    """A 20,000-word pseudo-language with Zipf frequencies: it compresses like real prose (about 2.5x), not
    like a handful of repeated words."""
    if not _VOCAB:
        _VOCAB.extend(WORDS)
        while len(_VOCAB) < 20000:
            _VOCAB.append("".join(rng.choice(SYLLABLES) for _ in range(rng.randint(1, 4))))
    return _VOCAB


def text(rng: random.Random, n: int) -> str:
    words = vocabulary(rng)
    picks = [words[min(len(words) - 1, int(rng.paretovariate(1.1)) - 1)] if rng.random() < 0.7 else
             rng.choice(words) for _ in range(n)]
    return " ".join(picks)


def length(rng: random.Random, assistant: bool) -> int:
    """Words per message: short questions, longer answers (log-normal, about 25 and 150 words)."""
    return max(3, min(3000, int(rng.lognormvariate(4.8 if assistant else 3.0, 0.8))))


def setup(work: Path):
    from tablerond import clis, config, room
    config.SETTINGS_PATH = work / "data" / "settings.json"
    config.CFG.clear()
    config.CFG.update(config.load_settings(config.SETTINGS_PATH))
    clis.DETECTED.set()
    return Handlers(room.Room())


class Handlers:
    """The page's handlers called in-process, like the window's backend, without Qt."""

    def __init__(self, room):
        from tablerond.cli_updates import Updates
        from tablerond.library_service import LibraryService
        from tablerond.server import routes
        from tablerond.team_service import Teams
        from tablerond.workspaces import Workspaces
        self.room = room
        updates = Updates(demo=False)
        teams = Teams(room, updates)
        self.library = LibraryService(room)
        self.get, self.post = routes(room, updates=updates, teams=teams, copies=Workspaces(teams),
                                     library=self.library)

    def call(self, route: str, data: dict | None = None, *, method: str | None = None):
        data = json.loads(json.dumps(data or {}))
        if method == "GET":
            return self.get[route]({k: str(v) for k, v in data.items() if v is not None})
        return self.post[route](data)


def wait_job(backend, job: str, first_progress: list | None = None, waits: list | None = None) -> tuple[dict, float]:
    """Follow a job to its end. With `waits`, an owner's write (high priority) is made every 0.1 s meanwhile
    and its wait for the writer recorded: how long a rename would hang during the job."""
    stop = threading.Event()

    def probe():
        from tablerond.library_store import Priority
        lib = backend.library.lib
        while not stop.is_set():
            began = time.perf_counter()
            lib.write(lambda conn: conn.execute("SELECT 1").fetchone(), priority=Priority.HIGH)
            waits.append(time.perf_counter() - began)
            stop.wait(0.1)
    prober = threading.Thread(target=probe, daemon=True) if waits is not None else None
    if prober:
        prober.start()
    try:
        return _wait_job(backend, job, first_progress)
    finally:
        stop.set()
        if prober:
            prober.join()


def _wait_job(backend, job: str, first_progress: list | None = None) -> tuple[dict, float]:
    start = time.perf_counter()
    while True:
        state = backend.call("/api/library/status", method="GET")["jobs"][job]
        if first_progress is not None and not first_progress and state.get("progress"):
            first_progress.append(time.perf_counter() - start)
        if state["state"] != "running":
            if state["state"] != "done":
                raise RuntimeError(f"job {job}: {state}")
            return state.get("report") or {}, time.perf_counter() - start
        time.sleep(0.05)


def index_job(backend) -> str:
    """The indexing job a sync starts by itself, or a new one when it already finished."""
    time.sleep(0.3)
    for job, info in backend.call("/api/library/status", method="GET")["jobs"].items():
        if info["kind"] == "index" and info["state"] == "running":
            return job
    return backend.call("/api/library/index", {})["job"]


def generate(work: Path, args) -> dict:
    """Tablerond projects: `conversations` chats spread over ten projects, `messages` in total."""
    from tablerond import config
    rng = random.Random(7)
    per = max(1, args.messages // args.conversations)
    projects, made = [], 0
    start = time.perf_counter()
    for p in range(10):
        project = work / "projects" / f"project-{p}"
        project.mkdir(parents=True, exist_ok=True)
        projects.append(project)
        for c in range(args.conversations // 10):
            name = "2026%04d-%06d" % (p, c)
            folder = config.chat_root(project) / name
            folder.mkdir(parents=True, exist_ok=True)
            topic = f"{text(rng, 4)} BENCH-{p}-{c}"
            messages = [{"id": i, "who": ("owner", "claude", "codex")[i % 3], "t": 1_780_000_000 + i,
                         "text": text(rng, length(rng, i % 3 != 0)) + (f" MARK-{p}-{c}-{i}" if i % 25 == 0 else "")}
                        for i in range(per)]
            state = {"format": 4, "id": name, "title": topic, "created": 1_780_000_000.0, "updated": 1_780_000_000.0 + per,
                     "lang": "en", "members": ["claude", "codex"], "mode": "discuss", "messages": messages,
                     "spent": {"tokens": 0, "usd": 0.0, "by": {}}}
            (folder / "chat.json").write_text(json.dumps(state), encoding="utf-8")
            made += per
    return {"projects": len(projects), "paths": [str(p) for p in projects], "messages": made, "seconds": round(time.perf_counter() - start, 1),
            "mib": round(folder_mib(work / "projects"), 1)}


def big_transcript(work: Path, mib: int) -> Path:
    """A Codex home with one transcript of about `mib` MiB, once plain and once compressed (another thread)."""
    from compression import zstd
    home = work / "codex-home"
    day = home / "sessions" / "2026" / "05" / "01"
    day.mkdir(parents=True, exist_ok=True)
    rng = random.Random(11)
    chunks = [text(rng, 1400) for _ in range(64)]  # about 8 KiB per message, varied like a real transcript
    for n, compress in ((1, False), (2, True)):
        tid = "019a0000-0000-7000-8000-%012d" % n
        path = day / f"rollout-2026-05-01T10-00-0{n}-{tid}.jsonl"
        meta = {"type": "session_meta", "timestamp": "2026-05-01T10:00:00.000Z",
                "payload": {"id": tid, "cwd": str(work / "projects" / "project-0"), "cli_version": "0.177.4",
                            "originator": "codex_exec", "timestamp": "2026-05-01T10:00:00.000Z"}}
        sink = zstd.ZstdCompressor() if compress else None
        written = 0
        with open(path.with_name(path.name + ".zst") if compress else path, "wb") as out:
            def put(record):
                nonlocal written
                data = (json.dumps(record) + "\n").encode()
                written += len(data)
                out.write(sink.compress(data) if sink else data)
            put(meta)
            i = 0
            while written < mib * 2**20:
                role = "user" if i % 2 == 0 else "assistant"
                part = "input_text" if role == "user" else "output_text"
                put({"type": "response_item", "timestamp": "2026-05-01T10:00:01.000Z", "payload": {
                    "type": "message", "id": f"msg-{i}", "role": role,
                    "content": [{"type": part, "text": f"BIG-{n}-{i} {rng.choice(chunks)} {text(rng, 40)}"}]}})
                i += 1
            if sink:
                out.write(sink.flush())
    return home


def timings(values: list[float]) -> dict:
    values = sorted(values)
    p95 = values[min(len(values) - 1, int(round(0.95 * (len(values) - 1))))]
    return {"median_ms": round(statistics.median(values) * 1000, 1), "p95_ms": round(p95 * 1000, 1),
            "max_ms": round(values[-1] * 1000, 1), "runs": len(values)}


def timed(fn, runs: int) -> dict:
    values = []
    for _ in range(runs):
        start = time.perf_counter()
        fn()
        values.append(time.perf_counter() - start)
    return timings(values)


def measure(backend, work: Path, runs: int) -> dict:
    """Tree, search and reader timings on the catalogue as it is."""
    call = backend.call
    rng = random.Random(3)
    out = {}
    first = time.perf_counter()
    roots = call("/api/library/tree", {"view": "project"}, method="GET")["nodes"]
    out["first_call_ms"] = round((time.perf_counter() - first) * 1000, 1)
    project = max((n for n in roots if n.get("kind") == "project"), key=lambda n: n.get("total", 0))
    out["tree_roots"] = timed(lambda: call("/api/library/tree", {"view": "project"}, method="GET"), runs)
    out["tree_first_page"] = timed(lambda: call("/api/library/tree", {"view": "project", "node": project["node"]},
                                                method="GET"), runs)
    out["tree_far_page"] = timed(lambda: call("/api/library/tree", {"view": "project", "node": project["node"],
                                                                     "offset": 900}, method="GET"), runs)
    out["recent"] = timed(lambda: call("/api/library/special", {"name": "recent"}, method="GET"), runs)
    with backend.library.lib.read() as conn:
        per = max(1, conn.execute("SELECT count(*) FROM conversations WHERE origin = 'tablerond'").fetchone()[0] // 10)
    queries = [f"MARK-{rng.randrange(10)}-{rng.randrange(per)}-0" for _ in range(runs)]
    words = [" ".join(rng.sample(WORDS, 2)) for _ in range(runs)]
    it = iter(queries)
    out["search_identifier"] = timed(lambda: call("/api/library/search", {"q": next(it), "mode": "exact"},
                                                  method="GET"), runs)
    it2 = iter(words)
    out["search_common_words"] = timed(lambda: call("/api/library/search", {"q": next(it2), "mode": "exact"},
                                                    method="GET"), runs)
    hit = call("/api/library/search", {"q": queries[0], "mode": "exact"}, method="GET")["results"]
    out["search_found"] = bool(hit)
    chat = hit[0]["conversation"] if hit else None
    if chat:
        out["open_conversation"] = timed(lambda: call("/api/library/chat", {"id": chat}, method="GET"), min(runs, 10))
    with backend.library.lib.read() as conn:
        big = conn.execute("SELECT id FROM conversations WHERE origin = 'codex' ORDER BY id LIMIT 1").fetchone()
        deep = conn.execute("SELECT id FROM folders ORDER BY length(id) LIMIT 1").fetchone()
    if big:
        out["open_large_transcript"] = timed(lambda: call("/api/library/chat", {"id": big[0]}, method="GET"), 3)
        out["open_large_transcript_late_page"] = timed(
            lambda: call("/api/library/chat", {"id": big[0], "offset": 40000}, method="GET"), 3)
    deepest = (work / "deepest.txt").read_text().strip() if (work / "deepest.txt").exists() else None
    if deepest:
        out["deep_tree_children"] = timed(lambda: call("/api/library/tree", {"view": "project",
                                                                              "node": "folder:" + deepest},
                                                       method="GET"), runs)
    out["peak_memory_mib"] = round(peak_memory_mib(), 1)
    return out


def build(work: Path, args) -> dict:
    report = {"python": sys.version.split()[0], "platform": sys.platform, "cpu_count": os.cpu_count()}
    report["generate"] = generate(work, args)
    backend = setup(work)
    for project in report["generate"].pop("paths"):
        backend.room.add_project(project)
    call = backend.call
    connected = call("/api/library/connect", {"connector": "tablerond", "retention": "snapshot"})
    start = time.perf_counter()
    plan = call("/api/library/preview", {"connection": connected["connection"]})
    report["preview_seconds"] = round(time.perf_counter() - start, 1)
    report["peak_memory_after_generate_mib"] = round(peak_memory_mib(), 1)
    progress: list[float] = []
    waits: list[float] = []
    result, seconds = wait_job(backend, call("/api/library/apply", {"token": plan["token"], "projects": "all"})["job"],
                               progress, waits)
    report["import"] = {"seconds": round(seconds, 1), "added": result.get("added"),
                        "first_progress_s": round(progress[0], 2) if progress else None,
                        "messages_per_s": round(report["generate"]["messages"] / seconds),
                        "owner_write_wait": timings(waits)}
    waits = []
    _, seconds = wait_job(backend, index_job(backend), waits=waits)
    report["index"] = {"seconds": round(seconds, 1), "owner_write_wait": timings(waits)}
    # Cancellation: start a refresh and stop it at once; the answer and navigation must stay prompt.
    job = call("/api/library/refresh", {"connection": connected["connection"]})["job"]
    time.sleep(0.5)
    start = time.perf_counter()
    call("/api/library/job-cancel", {"job": job})
    nav = time.perf_counter()
    call("/api/library/tree", {"view": "project"}, method="GET")
    nav = time.perf_counter() - nav
    while call("/api/library/status", method="GET")["jobs"][job]["state"] == "running":
        time.sleep(0.02)
    report["cancel"] = {"stopped_s": round(time.perf_counter() - start, 2), "tree_during_ms": round(nav * 1000, 1)}
    # A 1,000-level folder tree in the first project.
    project = next(n for n in call("/api/library/tree", {"view": "project"}, method="GET")["nodes"]
                   if n.get("kind") == "project")
    parent, start = None, time.perf_counter()
    for level in range(args.depth):
        parent = call("/api/library/organize", {"op": "folder", "name": f"Level {level}",
                                                "project": project["id"], "parent": parent})["folder"]
    report["deep_tree_build_s"] = round(time.perf_counter() - start, 1)
    (work / "deepest.txt").write_text(parent)
    # The large transcript, plain and compressed.
    home = big_transcript(work, args.transcript_mib)
    connected = call("/api/library/connect", {"connector": "codex", "path": str(home), "retention": "snapshot"})
    plan = call("/api/library/preview", {"connection": connected["connection"]})
    progress, waits = [], []
    result, seconds = wait_job(backend, call("/api/library/apply", {"token": plan["token"], "projects": "all"})["job"],
                               progress, waits)
    report["large_transcript"] = {"mib_each": args.transcript_mib, "seconds_both": round(seconds, 1),
                                  "added": result.get("added"), "first_progress_s": round(progress[0], 2) if progress else None,
                                  "import_owner_write_wait": timings(waits)}
    waits = []
    _, seconds = wait_job(backend, index_job(backend), waits=waits)
    report["large_transcript"]["index_seconds"] = round(seconds, 1)
    report["large_transcript"]["index_owner_write_wait"] = timings(waits)
    report["peak_memory_build_mib"] = round(peak_memory_mib(), 1)
    report["catalogue_mib"] = round(folder_mib(work / "data"), 1)
    report["source_mib"] = round(report["generate"]["mib"] + folder_mib(home), 1)
    report["catalogue_to_source"] = round(report["catalogue_mib"] / report["source_mib"], 2)
    report["warm"] = measure(backend, work, args.runs)
    backend.library.close() if hasattr(backend.library, "close") else None
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("work")
    parser.add_argument("--conversations", type=int, default=10000)
    parser.add_argument("--messages", type=int, default=1_000_000)
    parser.add_argument("--depth", type=int, default=1000)
    parser.add_argument("--transcript-mib", type=int, default=350)
    parser.add_argument("--runs", type=int, default=30)
    parser.add_argument("--measure-only", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    work = Path(args.work).resolve()
    if args.measure_only:
        backend = setup(work)
        print(json.dumps(measure(backend, work, args.runs)), flush=True)
        os._exit(0)  # the library writer thread does not need a clean shutdown for a read-only measurement
    if work.exists() and any(work.iterdir()):
        sys.exit("WORK_FOLDER must be new or empty")
    work.mkdir(parents=True, exist_ok=True)
    report = build(work, args)
    cold = subprocess.run([sys.executable, "-X", "utf8", __file__, str(work), "--measure-only",
                           "--runs", str(args.runs)], capture_output=True, text=True, check=True)
    report["new_process"] = json.loads(cold.stdout.strip().splitlines()[-1])
    print(json.dumps(report, indent=1), flush=True)
    os._exit(0)


if __name__ == "__main__":
    main()
