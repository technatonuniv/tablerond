"""Smoke-test an unpacked, trusted release in isolation. Never contact an AI service."""
import argparse
import http.client
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile


def check_vault():
    """Only for a disposable OS account or keyring on a fresh CI runner."""
    from tablerond import config, key_store, providers

    if not key_store.backend():
        raise RuntimeError("native key store unavailable")
    secret = secrets.token_urlsafe(32)
    ident = providers.configure(dict(op="add", provider="kimi", model="fixture", key=secret, remember=True))
    saved = providers.profile(ident)
    try:
        assert secret not in (config.storage() / "api.json").read_text("utf-8")
        providers._KEYS.clear()
        providers.reload_profiles()
        assert key_store.restore(saved) == secret and providers.ready(providers.profile(ident))
        providers.configure(dict(op="lock", id=ident))
        assert not providers.ready(providers.profile(ident))
        if key_store.backend() != "dpapi":
            try:
                key_store.restore(saved)
            except key_store.Unavailable:
                pass
            else:
                raise RuntimeError("synthetic credential still present")
        print("Verified storage, retrieval and removal with", key_store.backend())
    finally:
        if providers.profile(ident).get("vault"):
            key_store.discard(saved)


def smoke(root, vault):
    sys.path.insert(0, str(root))
    from tablerond import access, config, languages, room, server

    assert root == config.HOME and not (root / "data").exists()
    expected = f"Tablerond {config.VERSION}"
    command = [sys.executable, "-I", "-B", "run.py", "--version"]
    assert subprocess.check_output(command, cwd=root, text=True, timeout=15).strip() == expected
    if sys.platform != "win32":
        launcher = "./Start-Tablerond.command" if sys.platform == "darwin" else "./start.sh"
        assert subprocess.check_output([launcher, "--version"], cwd=root, text=True, timeout=15).strip() == expected

    with tempfile.TemporaryDirectory() as temp:
        config.SETTINGS_PATH = Path(temp) / "settings.json"
        config.CFG.update(config.load_settings(config.SETTINGS_PATH))
        if vault:
            check_vault()
        config.CFG["demo"] = True
        httpd = server.serve(room.Room(), 0)
        try:
            def get(path, headers):
                conn = http.client.HTTPConnection("127.0.0.1", httpd.server_port, timeout=5)
                try:
                    conn.request("GET", path, headers=headers)
                    response = conn.getresponse()
                    assert response.status == 200
                    return response.read(), response.getheader("Set-Cookie")
                finally:
                    conn.close()

            _, cookie = get("/?open=" + access.page_token(httpd.key), {})
            headers = {"Cookie": cookie.split(";")[0], access.HEADER: access.api_token(httpd.key)}
            for path in server.STATIC:
                assert get(path, headers)[0]
            meta = json.loads(get("/api/meta", headers)[0])
            assert meta["demo"] and meta["version"] == config.VERSION
            assert meta["languages"].keys() == languages.LANGUAGES.keys()
            for code in languages.LANGUAGES:
                guide = json.loads(get("/api/guide?lang=" + code, headers)[0])["text"]
                assert guide.startswith("# ") and guide.count("\n## ") == 15 and "ZIP" in guide  # the 15 chapters of the guide
                assert json.loads(get("/api/locale?lang=" + code, headers)[0])["ui"]
            print(expected, "passed packaged demo checks for", len(languages.LANGUAGES), "locales")
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--vault", action="store_true", help="Check a temporary keyring on a disposable runner")
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("release checks require assertions")
    smoke(args.folder.resolve(strict=True), args.vault)
