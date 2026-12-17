"""The library over HTTP: access checks, reviewed tokens, background jobs and the main owner flows."""
import http.client
import json
import socket
import threading
import time
from urllib.parse import quote

from test_tablerond import Base, wait
from test_transport import post_json
from tablerond import access, library_sources, server


class LibraryApi(Base):
    def setUp(self):
        super().setUp()
        self.source = self.room.new_chat(self.pid, "Library topic", members=["claude", "codex"])
        self.assertTrue(wait(lambda: len(self.source.state["messages"]) >= 3))
        self.source.set_paused(True)
        self.httpd = server.serve(self.room, 0)
        self.port = self.httpd.server_port
        self.proof = {"Cookie": access.set_cookie(self.port, self.httpd.key).split(";")[0],
                      access.HEADER: access.api_token(self.httpd.key)}

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        super().tearDown()

    def post(self, path, data, code=200):
        status, raw = post_json(self.port, path, self.proof, data)
        self.assertEqual(status, code, raw[:300])
        return json.loads(raw or b"{}")

    def get(self, path, code=200):
        with socket.create_connection(("127.0.0.1", self.port), timeout=4) as conn:
            head = {"Host": f"127.0.0.1:{self.port}", **self.proof}
            conn.sendall((f"GET {path} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in head.items()) + "\r\n")
                         .encode("ascii"))
            with http.client.HTTPResponse(conn) as response:
                response.begin()
                raw = response.read()
        self.assertEqual(response.status, code, raw[:300])
        return json.loads(raw)

    def job(self, started):
        job = started["job"]
        self.assertTrue(wait(lambda: self.get("/api/library/status")["jobs"][job]["state"] != "running"))
        info = self.get("/api/library/status")["jobs"][job]
        self.assertEqual(info["state"], "done", info)
        return info["report"]

    def test_requires_the_run_key(self):
        self.assertEqual(post_json(self.port, "/api/library/connect", {}, {"connector": "tablerond"})[0], 403)

    def test_connect_sync_browse_search_export_and_continue(self):
        connected = self.post("/api/library/connect", {"connector": "tablerond", "retention": "snapshot"})
        plan = self.post("/api/library/preview", {"connection": connected["connection"]})
        self.assertEqual(plan["counts"]["add"], 1)
        self.assertEqual(self.post("/api/library/apply", {"token": "forged", "projects": "all"}, 400)["error"],
                         "libraryExpired")
        report = self.job(self.post("/api/library/apply", {"token": plan["token"], "projects": "all"}))
        self.assertEqual(report["added"], 1)
        roots = self.get("/api/library/tree?view=project")["nodes"]
        self.assertTrue(roots)
        with self.httpd_lib() as conn:
            chat = conn.execute("SELECT id FROM conversations").fetchone()[0]
        detail = self.get(f"/api/library/chat?id={chat}")
        self.assertGreaterEqual(detail["total"], 3)
        self.job(self.post("/api/library/index", {}))
        found = self.get("/api/library/search?q=" + quote("Library topic") + "&mode=exact")
        self.assertEqual(found["results"][0]["conversation"], chat)
        selection = self.post("/api/library/select", {"scope": {"conversations": [chat]}})
        self.post("/api/library/export", {"selection": selection["token"], "digest": "stale", "format": "html",
                                          "folder": str(self.project.parent / "out")}, 400)
        receipt = self.job(self.post("/api/library/export", {
            "selection": selection["token"], "digest": selection["digest"], "format": "markdown",
            "folder": str(self.project.parent / "out")}))
        self.assertEqual(receipt["files"][0]["state"], "verified")
        packet = self.post("/api/library/packet", {"selection": selection["token"], "digest": selection["digest"],
                                                   "next": "What next?"})
        self.assertIn("REFERENCE HISTORY", packet["text"])
        calls = len(self.calls)
        made = self.post("/api/library/continue", {"packet": packet["token"], "digest": packet["digest"],
                                                   "project": self.pid, "members": ["claude", "codex"]})
        time.sleep(0.3)
        self.assertEqual(len(self.calls), calls)  # paused until the owner writes
        self.assertIn(made["chat"], {f"{self.pid}/{c.name}" for c in self.room.chat_folders(self.pid)})
        options = self.post("/api/library/open-options", {"conversations": [chat], "destination": "gemini-apps"})
        self.assertEqual([o["result"] for o in options["options"]], ["original", "branch", "context"])

    def test_a_scan_runs_as_a_job_with_a_count_and_stops_when_asked(self):
        cid = self.post("/api/library/connect", {"connector": "tablerond"})["connection"]
        plan = self.job(self.post("/api/library/preview", {"connection": cid, "job": True}))
        self.assertEqual(plan["counts"]["add"], 1)
        report = self.job(self.post("/api/library/apply", {"token": plan["token"], "projects": "all"}))
        self.assertEqual(report["added"], 1)
        service = self.httpd.services[2]
        # A reader that only passes checkpoints still shows a count, and Stop ends the job without a failure.
        gate = threading.Event()

        def slow(progress, cancel):
            for _ in range(10000):
                library_sources.check(cancel)
                gate.set()
                time.sleep(0.001)
            return {"never": True}
        job = service._job("scan", slow, steps=True)
        self.assertTrue(gate.wait(5))
        self.assertTrue(wait(lambda: (self.get("/api/library/status")["jobs"][job].get("progress") or {})
                             .get("done", 0) > 0))
        self.assertEqual(self.get("/api/library/status")["jobs"][job]["progress"]["unit"], "items")
        self.assertTrue(self.post("/api/library/job-cancel", {"job": job})["cancelled"])
        self.assertEqual(self.job({"job": job}), {"cancelled": True})

    def test_components_reconnect_and_opening_at_a_hit(self):
        groups = {c["group"]: c for c in self.get("/api/library/components")["components"]}
        self.assertEqual(set(groups), {"encryption", "desktop", "semantic"})
        self.assertTrue(all(c["files"] or not c["supported"] for c in groups.values()))
        self.post("/api/library/component", {"op": "install", "group": "nope"}, 200)  # fails inside the job
        cid = self.post("/api/library/connect", {"connector": "tablerond"})["connection"]
        plan = self.post("/api/library/preview", {"connection": cid})
        self.job(self.post("/api/library/apply", {"token": plan["token"], "projects": "all"}))
        # Indexing starts by itself after a sync; a manual request follows the running job.
        self.post("/api/library/text-index", {"connection": cid, "enabled": True})
        self.assertTrue(wait(lambda: self.get("/api/library/search?q=" + quote("Library topic"))["results"]))
        self.job(self.post("/api/library/index", {}))
        self.post("/api/library/disconnect", {"connection": cid})
        self.post("/api/library/reconnect", {"connection": cid, "retention": "mirror"})
        status = self.get("/api/library/status")
        self.assertEqual([(c["state"], c["retention"]) for c in status["connections"]], [("connected", "mirror")])
        chat = status["counts"] and self.get("/api/library/special?name=recent")["rows"][0]["id"]
        reply = self.get(f"/api/library/chat?id={chat}")["messages"][-1]
        word = max(reply["text"].split(), key=len).strip(".,:;!?*`")
        hit = self.get("/api/library/search?q=" + quote(word) + "&mode=exact")["results"][0]
        self.assertIsNotNone(hit["message"])
        opened = self.get(f"/api/library/chat?id={hit['conversation']}&message={quote(str(hit['message']))}")
        self.assertIn(hit["message"], [m["id"] for m in opened["messages"]])

    def httpd_lib(self):
        service = self.httpd.services[2]
        return service.lib.read()
