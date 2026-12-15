"""HTTP and browser-facing security tests. All web downloads use mock connections."""
from __future__ import annotations

import http.client
import json
import re
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from email.message import Message
from urllib.parse import urlsplit
from unittest.mock import patch, MagicMock

from test_tablerond import Base, wait
from tablerond import access, attachments, config, drafts, server


class FetchTest(Base):
    @staticmethod
    def response(status, data=b"", redirect=None):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = data
        response.headers = Message()
        response.status = status
        if redirect:
            response.headers["Location"] = redirect
        conn = MagicMock()
        conn.getresponse.return_value = response
        return conn, response

    def test_redirect_body_is_never_drained(self):
        a, redirect = self.response(302, redirect="/index.html")
        b, final = self.response(200, b"<html><title>Test</title><p>Safe</p></html>")
        with patch.object(attachments, "public_addresses", return_value=[]), patch.object(
                attachments, "public_connection", side_effect=[a, b]):
            title, text = attachments.fetch_page("https://example.invalid/")
        self.assertEqual(title, "Test")
        self.assertIn("Safe", text)
        redirect.read.assert_not_called()
        final.read.assert_called_once_with(attachments.PAGE_BYTES + 1)
        a.close.assert_called_once()
        b.close.assert_called_once()

    def test_forbidden_redirect_has_no_second_connection(self):
        conn, resp = self.response(307, redirect="http://127.0.0.1/")
        answers = [[(2, 1, 6, "", ("93.184.215.14", 80))], [(2, 1, 6, "", ("127.0.0.1", 80))]]
        with patch.object(socket, "getaddrinfo", side_effect=answers), patch.object(
                attachments, "public_connection", return_value=conn) as connect:
            with self.assertRaisesRegex(ValueError, "only public"):
                attachments.fetch_page("http://example.invalid")
        self.assertEqual(connect.call_count, 1)
        resp.read.assert_not_called()

    def test_final_body_limit_and_redirect_count(self):
        conn, _ = self.response(200, b"x" * 11)
        with patch.object(attachments, "public_addresses"), patch.object(attachments, "public_connection", return_value=conn), \
                patch.object(attachments, "PAGE_BYTES", 10):
            with self.assertRaisesRegex(ValueError, "too large"):
                attachments.fetch_page("http://example.invalid")
        conn, redirect = self.response(301, redirect="/next")
        with patch.object(attachments, "public_addresses"), patch.object(attachments, "public_connection", return_value=conn) as connect:
            with self.assertRaisesRegex(ValueError, "too many redirects"):
                attachments.fetch_page("http://example.invalid")
        self.assertEqual(connect.call_count, attachments.MAX_REDIRECTS + 1)
        redirect.read.assert_not_called()

    def test_dns_deadline_does_not_connect_after_cancellation(self):
        release = threading.Event()
        with patch.object(socket, "getaddrinfo", side_effect=lambda *a, **k: release.wait(5) and []), \
                patch.object(attachments, "public_connection") as connect:
            try:
                with self.assertRaisesRegex(ValueError, "timed out"):
                    attachments.fetch_page("http://example.invalid", deadline=time.monotonic() + 0.1)
            finally:
                release.set()
            connect.assert_not_called()

    def test_hanging_page_does_not_block_another_chat_or_leave_a_folder(self):
        c, key = self.start(max_run=1)
        self.assertTrue(wait(lambda: c.paused))
        entered, release = threading.Event(), threading.Event()

        def hang(*args, **kwargs):
            entered.set()
            release.wait(6)
            raise ValueError("cancelled")

        with patch.object(attachments, "fetch_page", side_effect=hang), ThreadPoolExecutor(2) as pool:
            future = pool.submit(self.start, "Blocked", attachments=[dict(kind="url", url="https://example.invalid")])
            try:
                self.assertTrue(entered.wait(2))
                self.assertIs(self.room.peek(key), c)
                pool.submit(self.room.stop, key).result(timeout=2)
                self.assertTrue(c.stopped)
            finally:
                release.set()
            with self.assertRaisesRegex(ValueError, "cancelled"):
                future.result()
        self.assertEqual(self.room.chat_folders(self.pid), [c.dir])

    def test_deleted_chat_is_not_resurrected_by_late_attachments(self):
        c, key = self.start(max_run=1)
        self.assertTrue(wait(lambda: c.paused))
        entered, release = threading.Event(), threading.Event()

        def late(*args, **kwargs):
            entered.set()
            release.wait(6)
            return "Title", "Late page"

        with patch.object(attachments, "fetch_page", side_effect=late), ThreadPoolExecutor(2) as pool:
            send = pool.submit(self.room.say, key, "Later", [dict(kind="url", url="https://example.invalid")])
            try:
                self.assertTrue(entered.wait(3))
                pool.submit(self.room.delete, key).result(timeout=2)
            finally:
                release.set()
            with self.assertRaises((ValueError, KeyError, FileNotFoundError)):
                send.result()
        self.assertFalse(c.dir.exists())


def post_json(port, url, headers, data):
    # The server can reject headers before reading the body. Send both together to avoid a
    # Windows TCP reset when a second send races the server closing a rejected connection.
    body = json.dumps(data).encode("ascii")
    fields = {"Host": f"127.0.0.1:{port}", "Content-Type": "application/json",
              "Content-Length": str(len(body)), **headers}
    head = f"POST {url} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in fields.items())
    with socket.create_connection(("127.0.0.1", port), timeout=4) as conn:
        conn.sendall(head.encode("ascii") + b"\r\n" + body)
        with http.client.HTTPResponse(conn) as response:
            response.begin()
            return response.status, response.read()


class LocalTest(Base):
    def setUp(self):
        super().setUp()
        self.http = server.serve(self.room, 0)
        self.port = self.http.server_port
        self.key = self.http.key
        self.cookie = access.set_cookie(self.port, self.key).split(";")[0]
        self.headers = {"Cookie": self.cookie, access.HEADER: access.api_token(self.key)}

    def tearDown(self):
        self.http.shutdown()
        self.http.server_close()
        super().tearDown()

    def get(self, url, headers=None, data=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=4)
        try:
            request_headers = dict(self.headers if headers is None else headers)
            request_headers["Content-Type"] = "application/json"
            conn.request("GET" if data is None else "POST", url, json.dumps(data) if data is not None else None,
                         headers=request_headers)
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def test_json_export_is_history_without_continuation_permissions(self):
        c, key = self.start(web=True)
        with c.lock:
            c.state["sessions"]["claude"] = "fixture-1"
            c.save()
        status, body = self.get("/api/export?fmt=json&chat=" + key)
        self.assertEqual(status, 200)
        saved = json.loads(body)
        self.assertFalse(saved["sessions"] or saved["seen"] or saved["web"])
        self.assertEqual(saved["messages"][0]["text"], "Topic")
        self.assertEqual(c.state["sessions"]["claude"], "fixture-1")
        self.assertTrue(c.state["web"])

    def test_cli_changes_and_file_dialog_require_both_proofs(self):
        for url in ("/api/agents/path", "/api/pick-cli"):
            for headers in ({}, {"Cookie": self.cookie}, {**self.headers, "Origin": "https://other.invalid"}):
                self.assertEqual(post_json(self.port, url, headers, {"agent": "codex", "path": ""})[0], 403)

    def test_page_scripts_are_all_served_and_private(self):
        code, page = self.get("/")
        self.assertEqual(code, 200)
        paths = re.findall(r'<script src="([^"]+)"', page.decode())
        self.assertIn("/team-controls.js", paths)
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(self.get(path, {})[0], 403)
                self.assertEqual(self.get(path, {"Cookie": self.cookie}), (200, (config.WEB / path[1:]).read_bytes()))

    def test_installer_workflow_exercises_demo_team_and_retained_build(self):
        from desktop.smoke import check_team
        chat, key = self.start(max_run=1)
        self.assertTrue(wait(lambda: chat.paused))
        def request(route, args=None):
            status, body = self.get(route, data=args)
            self.assertEqual(status, 200, body[:100])
            return body
        self.http.shutdown()
        self.http.server_close()
        with patch.dict(config.CFG, demo=True):
            self.http = server.serve(self.room, 0)
            self.port = self.http.server_port
            self.headers = {"Cookie": access.set_cookie(self.port, self.http.key).split(";")[0],
                            access.HEADER: access.api_token(self.http.key)}
            check_team(request, self.pid, key, self.project)

    def test_all_managed_actions_require_two_proofs_and_same_origin(self):
        with patch.dict(config.CFG, demo=True):
            _, post = server.routes(self.room)
        for url in post:
            if url.startswith(("/api/team/", "/api/workspace/", "/api/cli/")):
                for headers in ({}, {"Cookie": self.cookie}, {**self.headers, "Origin": "https://other.invalid"}):
                    self.assertEqual(post_json(self.port, url, headers, {})[0], 403)
        for url in ("/api/team/archives", "/api/workspace/view", "/api/workspace/artifact"):
            self.assertEqual(self.get(url, {"Cookie": self.cookie})[0], 403)

    def test_api_settings_are_private_and_never_serialize_the_key(self):
        from tablerond import providers, api_client
        self.addCleanup(providers._KEYS.clear)
        self.addCleanup(providers.profiles().clear)
        route = "/api/agents/api"
        secret = "demo-only-fictional-key"
        body = {"op": "add", "provider": "glm", "model": "demo-glm", "key": secret}
        for headers in ({}, {"Cookie": self.cookie}, {**self.headers, "Origin": "https://other.invalid"}):
            self.assertEqual(post_json(self.port, route, headers, body)[0], 403)
        self.assertEqual(post_json(self.port, route, self.headers, {**body, "key": secret * 1000})[0], 400)
        with patch.object(api_client, "request", return_value=api_client.Answer("Safe reply", (5, 6), False)) as request:
            code, result = self.get(route, data=body)
            self.assertEqual(code, 200)
            ident = json.loads(result)["id"]
            self.assertNotIn(secret.encode(), result)
            request.assert_not_called()
            self.assertTrue(json.loads(self.get("/api/meta")[1])["agents"][ident]["found"])
            code, result = self.get("/api/chats/new", data={"project": self.pid, "topic": "API only",
                                                             "mode": "ask", "members": [ident],
                                                             "api_consent": {ident: "default"}})
            self.assertEqual(code, 200)
            chat = json.loads(result)["chat"]
            self.assertTrue(wait(lambda: len(self.room.peek(chat).state["messages"]) > 1))
            self.assertEqual(self.get("/api/chat/stop", data={"chat": chat})[0], 200)
            self.assertEqual(self.get("/api/chat/allow-api", data={"chat": chat, "ids": []})[0], 400)
            self.assertEqual(self.get("/api/chat/allow-api", data={"chat": chat, "ids": [ident],
                                                                          "consent": {ident: "default"}})[0], 200)
            request.assert_called_once()
            for url in ("/api/meta", "/api/poll?chat=" + chat, "/api/export?fmt=json&chat=" + chat,
                        "/api/export?fmt=html&chat=" + chat, "/api/export?fmt=md&chat=" + chat):
                status, content = self.get(url)
                self.assertEqual(status, 200)
                self.assertNotIn(secret.encode(), content)
        self.assertEqual(self.get(route, data={"op": "lock", "id": ident})[0], 200)
        self.assertFalse(json.loads(self.get("/api/meta")[1])["agents"][ident]["found"])
        self.assertEqual(self.get(route, data={"op": "remove", "id": ident})[0], 200)
        self.assertNotIn(ident, json.loads(self.get("/api/meta")[1])["order"])

    def test_cookie_and_expired_proofs_do_not_authorize_sensitive_routes(self):
        launch = urlsplit(access.launch_url(self.port, self.key))
        self.assertNotIn(self.key, launch.query)
        self.assertNotIn(self.key, self.cookie)
        self.assertEqual(launch.fragment, "key=" + self.key)
        self.assertNotIn(self.headers[access.HEADER], self.cookie)
        for headers in ({"Cookie": self.cookie}, {access.HEADER: self.headers[access.HEADER]},
                        {"Cookie": self.cookie, access.HEADER: access.page_token(self.key)},
                        {"Cookie": self.cookie, access.HEADER: access.api_token(access.new_key())}):
            for url in ("/api/meta", "/api/poll", "/api/tree", "/api/drafts", "/api/export", "/api/file",
                        "/api/guide?lang=ru", "/api/locale?lang=he"):
                self.assertEqual(self.get(url, headers)[0], 403, url)
            self.assertEqual(self.get("/api/defaults", headers, {"work_mode": True})[0], 403)
            for url in ("/api/chat/review-api", "/api/chat/allow-api", "/api/agents/access", "/api/agents/api"):
                self.assertEqual(self.get(url, headers, {})[0], 403)
        self.assertFalse(config.CFG["work_mode"])
        self.assertEqual(self.get("/api/meta")[0], 200)

    def test_hello_checks_instance_and_mode(self):
        access.save(self.port, self.key)
        self.assertTrue(server.already_running(self.port))
        with self.assertRaises(SystemExit):
            server.already_running(self.port, demo=True)
        access.save(self.port, access.new_key())
        with self.assertRaises(SystemExit):
            server.already_running(self.port)

    def test_invalid_unicode_and_nonfinite_values_never_reach_the_handler(self):
        body = {"key": "new/" + self.pid, "text": "valid"}
        for bad in ("\ud800", {"\udfff": 1}, [float("inf")], float("nan")):
            self.assertEqual(self.get("/api/drafts", data=dict(body, extra=bad))[0], 400)
        self.assertEqual(drafts.load(), {})
        self.assertEqual(self.get("/api/drafts", data=dict(body, text="🍀 हिन्दी שלום"))[0], 200)

    def test_drafts_only_saved_under_data_and_conflict_is_preserved(self):
        key = "new/" + self.pid
        for text in ("One", "Two"):
            status, data = self.get("/api/drafts", data={"key": key, "text": text, "migrate": True})
            self.assertEqual(status, 200)
            self.assertTrue(json.loads(data)["saved"])
        self.assertEqual(json.loads(self.get("/api/drafts")[1]), {key: "One"})
        recovered = list(config.storage().glob("draft-recovered-*.json"))
        self.assertEqual(len(recovered), 1)
        self.assertEqual(json.loads(recovered[0].read_bytes())["text"], "Two")
        self.assertFalse(list(self.project.iterdir()))
        self.assertEqual(self.get("/api/drafts", data={"key": key, "text": ""})[0], 200)
        self.assertEqual(drafts.load(), {})
        self.assertEqual(self.get("/api/drafts", data={"key": "../any", "text": "test"})[0], 400)

    def test_serves_only_recorded_validated_attachments(self):
        c, key = self.start(attachments=[dict(kind="text", name="x.txt", content="ok")])
        self.assertTrue(wait(lambda: c.paused))
        path = "/api/file?chat=" + key + "&f="
        item = c.state["messages"][0]["attachments"][0]
        self.assertEqual(self.get(path + item["file"]), (200, b"ok"))
        (c.dir / "attachments" / "unknown.txt").write_bytes(b"other")
        self.assertEqual(self.get(path + "attachments/unknown.txt")[0], 404)
        item["file"] = "attachments/../chat.json"
        self.assertEqual(self.get(path + item["file"])[0], 404)

    def test_invalid_framing_is_rejected(self):
        for extra in ({"Content-Length": "-1"}, {"Content-Length": "48000001"}, {"Transfer-Encoding": "chunked"}):
            self.assertEqual(self.get("/api/defaults", {**self.headers, **extra}, {})[0], 400)

    def test_bounded_admission_and_idle_timeout(self):
        # A reduced local pool exercises the same admission path without any load test.
        with patch.object(server.LocalServer, "max_clients", 1):
            single = server.serve(self.room, 0)
        single.RequestHandlerClass.timeout = 0.3
        try:
            with socket.create_connection(single.server_address, timeout=3) as waiting:
                self.assertTrue(wait(lambda: single.slots._value == 0, 2))
                with socket.create_connection(single.server_address, timeout=3) as second:
                    self.assertEqual(second.recv(1), b"")
                self.assertEqual(waiting.recv(1), b"")
            self.assertTrue(wait(lambda: single.slots._value == 1, 2))
            conn = http.client.HTTPConnection(*single.server_address, timeout=2)
            try:
                conn.request("GET", "/api/hello")
                self.assertEqual(conn.getresponse().status, 200)
            finally:
                conn.close()
        finally:
            single.shutdown()
            single.server_close()

    def test_no_other_bind_address(self):
        with self.assertRaises(ValueError):
            server.serve(self.room, 0, host="localhost")
