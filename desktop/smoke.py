"""Start a packaged launcher with no Python on PATH. Use a disposable folder and simulated replies."""
import hmac
import http.client
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time


def check_team(request, pid, chat, project):
    """Exercise the packaged scheduler and executor with a throwaway project and stand-ins."""
    def api(route, args=None):
        return json.loads(request("/api/" + route, args))

    sample = dict(name="Package test", project=pid, roster=[
        dict(grade="architect", parent="owner", specialty="", profile="demo-local")],
        brief=dict(objective="Check the packaged application", exclusions="", criteria=["Return a report"],
                   assignments=[""], files=[], allowance=1, language="en",
                   review=dict(level=0, rule="majority", threshold=None)))
    sample["mandate"] = dict(staffing="supervised", targets={"S1": ["C1"]}, resources=dict(caps={"calls": 1}))
    probe = dict(profile="demo-local")
    for step in ("request", "result", "correct"):
        preview = api("team/probe-preview", probe)
        assert preview["step"] == step
        proof = api("team/probe", dict(token=preview["token"]))
        probe = dict(next=proof.get("next"))
    assert proof["evidence"]["protocol"] == "verified"
    plan = api("team/preflight", sample)
    ident = api("team/launch", dict(token=plan["token"]))["id"]
    route = "team/view?id=" + ident
    revision = api(route)["revision"]
    plan = api("team/batch-preview", dict(id=ident, revision=revision, calls=1, parallel=1, seconds=30,
                                         reserve=0, unattended=False, disconnect=False))
    api("team/batch", dict(token=plan["token"]))
    for _ in range(50):
        view = api(route)
        if not view["run"]["active"]:
            break
        time.sleep(0.1)
    assert view["delivery"]["ready"] and view["usage"]["calls"] == 1
    api("team/control", dict(id=ident, run=view["run"]["id"], revision=view["revision"], action="accept",
                             version=view["delivery"]["version"]))
    view = api(route)
    assert view["run"]["status"] == "accepted" and view["run"]["checkpoints"]
    assert view["coverage"]["C1"]["attempts"]["S1"]
    intent = api("team/intent-preview", dict(id=ident, run=view["run"]["id"], revision=view["revision"],
                                          action="outcome", reason="Manually verified", seat="S1", count=0))
    api("team/intent", dict(token=intent["token"]))
    assert api(route)["run"]["defects"] == {"S1": 0}
    api("defaults", dict(work_mode=True))
    plan = api("workspace/preflight", dict(binding=dict(chat=chat), paths=["example.txt"], write=["example.txt"],
                                           tools=["create_file", "build"], tests=[]))
    assert plan["kind"] == "directory"
    ref = api("workspace/create", dict(token=plan["token"], kind=plan["kind"]))
    for tool, args in (("create_file", dict(path="example.txt", text="test")), ("build", dict(profile="source"))):
        result = api("workspace/execute", dict(ref, request=dict(request_id=tool, tool=tool,
            snapshot="V1" if tool == "create_file" else "V2", arguments=args)))
        ref["revision"] += 1
    review = api("workspace/review", dict(ref, action="drop"))
    assert api("workspace/decide", dict(token=review["token"]))["status"] == "dropped"
    artifact = request("/api/workspace/artifact?id=" + ref["id"] + "&artifact=" + result["result"]["artifact"])
    assert artifact.startswith(b"PK") and not (project / "example.txt").exists()
    view = api("workspace/view?id=" + ref["id"])
    inspection = api("workspace/inspect", dict(id=ref["id"], revision=view["revision"], artifact=result["result"]["artifact"]))
    assert "example.txt" in inspection["files"] and not inspection["item"]["accepted"]


def check(executable, version, root, *, discovery=False):
    root = root.resolve()
    project = root / "Project № 1"
    project.mkdir()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "TABLEROND_", "VIRTUAL_ENV"))}
    env["PATH"] = str(root)
    env["APPIMAGE_EXTRACT_AND_RUN"] = "1"
    command = [str(executable), "--demo", "--no-browser", "--port", str(port)]
    if discovery:
        # Exercise the installed binary outside demo mode. No live model or personal account is needed.
        command.remove("--demo")
        command.extend(["--data", str(root / "discovery")])
        env.update(HOME=str(root), USERPROFILE=str(root), CODEX_HOME=str(root), APPDATA=str(root))
        folder = root / ("npm" if os.name == "nt" else ".local/bin")
        folder.mkdir(parents=True)
        for directory, number in ((folder, "90.1.0"), (project, "90.2.0")):
            program = directory / ("codex.cmd" if os.name == "nt" else "codex")
            program.write_text((f"@echo codex-cli {number}\n" if os.name == "nt" else
                                f"#!/bin/sh\necho codex-cli {number}\n"), encoding="ascii", newline="\n")
            program.chmod(0o755)
    elif executable.name == "Tablerond":
        # A mounted DMG is read-only. Users copy its app to a writable folder.
        command.extend(["--data", str(root / "data")])
    data = Path(command[-1]) if "--data" in command else executable.parent / "data"
    assert not data.exists(), "Use a fresh installation for each test"
    proc = subprocess.Popen(command, cwd=root, env=env, start_new_session=os.name != "nt")
    headers = {}

    def request(url, body=None, expected=200):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("GET" if body is None else "POST", url, None if body is None else json.dumps(body), headers)
            reply = conn.getresponse()
            assert reply.status == expected, (url.split("?")[0], reply.status)
            if reply.getheader("Set-Cookie"):
                headers["Cookie"] = reply.getheader("Set-Cookie").split(";")[0]
            return reply.read()
        finally:
            conn.close()

    try:
        keyfile = data / f"session-{port}.key"
        deadline = time.monotonic() + 50
        while not keyfile.is_file():
            assert proc.poll() is None, f"launcher exited with {proc.returncode}"
            assert time.monotonic() < deadline, "launcher did not start"
            time.sleep(0.2)
        key = keyfile.read_bytes().strip()
        request("/api/meta", expected=403)
        proof = hmac.digest(key, b"static-ui", "sha256").hex()
        assert b"Tablerond" in request("/?open=" + proof)
        headers.update({"X-Tablerond-Key": hmac.digest(key, b"private-api", "sha256").hex(),
                        "Content-Type": "application/json"})
        meta = json.loads(request("/api/meta"))
        if discovery:
            assert not meta["demo"]
            for _ in range(120):
                if not meta["scanning"]:
                    break
                time.sleep(0.25)
                meta = json.loads(request("/api/meta"))
            assert meta["agents"]["codex"]["version"] == "90.1.0"
            for target, expected in ((str(program), "90.2.0"), ("", "90.1.0")):
                assert json.loads(request("/api/agents/path", {"agent": "codex", "path": target}))["found"]
                current = json.loads(request("/api/meta"))["agents"]["codex"]
                assert current["version"] == expected and current["manual"] == bool(target)
            print(executable.name, "OK: real CLI discovery, manual path with spaces and automatic reset")
            return
        assert meta["demo"] and meta["version"] == version and len(meta["languages"]) == 18
        for code in meta["languages"]:
            guide = json.loads(request("/api/guide?lang=" + code))["text"]
            assert guide.startswith("# ") and "--demo" in guide and "python run.py" not in guide
            assert guide.count("\n## ") == 10 and "ZIP" in guide
            assert json.loads(request("/api/locale?lang=" + code))["ui"]["desktopOpen"]
        for file in ("app.js", "session.js", "providers.js", "guide.js", "features.js", "app.css", "icon.svg",
                     "teams.js", "team-controls.js", "team-insights.js", "team-records.js", "team-governance.js",
                     "updates.js", "workspaces.js"):
            assert request("/" + file)
        pid = json.loads(request("/api/projects/add", {"path": str(project)}))["project"]["id"]
        cid = json.loads(request("/api/chats/new", dict(project=pid, topic="Demo", mode="ask",
                                                         members=["codex"])))["chat"].split("/")[1]
        state = project / ".tablerond" / cid / "chat.json"
        for _ in range(80):
            if any(m["who"] == "codex" for m in json.loads(state.read_bytes())["messages"]):
                check_team(request, pid, pid + "/" + cid, project)
                print(executable.name, version, "OK: isolated PATH, launch, access, 18 guides, chat, team, ZIP")
                return
            time.sleep(0.2)
        raise AssertionError("demo response missing")
    finally:
        if proc.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], check=True,
                               stdout=subprocess.DEVNULL)
            else:
                os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=15)


def check_window(executable: Path, root: Path) -> None:
    """The bundled Qt window starts offscreen, builds every section and exits with code 0."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "TABLEROND_", "VIRTUAL_ENV"))}
    env.update(PATH=str(root), APPIMAGE_EXTRACT_AND_RUN="1", QT_QPA_PLATFORM="offscreen")
    done = subprocess.run([str(executable), "--demo", "--window-smoke", "--data", str(root / "window")], cwd=root,
                          env=env, timeout=180, capture_output=True)
    assert done.returncode == 0, (done.returncode, done.stderr[-2000:])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        check(Path(sys.argv[1]).absolute(), sys.argv[2], Path(temp))
    with tempfile.TemporaryDirectory() as temp:
        check_window(Path(sys.argv[1]).absolute(), Path(temp))
    if "--discovery" in sys.argv:
        with tempfile.TemporaryDirectory() as temp:
            check(Path(sys.argv[1]).absolute(), sys.argv[2], Path(temp), discovery=True)
