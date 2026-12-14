"""Synthetic API exchanges only. No tests connect to a real AI service or need a credential."""
import json
import subprocess
import sys
from pathlib import Path
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import MagicMock, patch
from urllib.parse import urlsplit

from test_tablerond import Base, wait
from tablerond import api_client, api_runner, catalog, chat, clis, config, providers, registry, runners, server

SECRET = "dummy-private-credential"
FIXTURES = {
    "responses": {"output": [{"type": "reasoning"}, {"type": "message",
                   "content": [{"type": "output_text", "text": "OK"}]}],
                  "usage": {"input_tokens": 12, "output_tokens": 5}},
    "gemini": {"candidates": [{"content": {"parts": [{"text": "hidden", "thought": True}, {"text": "OK"}]}}],
               "usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": 2, "totalTokenCount": 17}},
    "messages": {"content": [{"type": "thinking"}, {"type": "text", "text": "OK"}],
                 "usage": {"input_tokens": 12, "output_tokens": 5}},
    "ollama": {"message": {"content": "OK"}, "prompt_eval_count": 12, "eval_count": 5},
    "chat": {"choices": [{"message": {"content": "<think>hidden</think>OK"}}],
             "usage": {"prompt_tokens": 12, "completion_tokens": 5}},
}
FIXTURES["completion"] = FIXTURES["chat"]


def profile(provider="kimi", **kw):
    endpoint = catalog.ENDPOINTS[provider]
    resource = {"region": "us-east-1", "account": "a" * 32, "workspace": "ws-example", "azure": "test"}
    fields = dict(op="add", provider=provider, model="test-model", resource=resource.get(endpoint.resource, ""))
    if not endpoint.local and not config.CFG.get("demo"):
        fields["key"] = SECRET
    return providers.configure({**fields, **kw})


class Profiles(Base):
    def setUp(self):
        super().setUp()
        providers.reload_profiles()

    def tearDown(self):
        providers._KEYS.clear()
        super().tearDown()

    def test_catalog_request_and_response_for_each_entry(self):
        self.assertTrue({"kimi", "glm", "qwen", "openai", "anthropic", "gemini", "ollama",
                         "deepseek", "openrouter", "mistral", "grok", "minimax"} <= catalog.ENDPOINTS.keys())
        paths = {"kimi": "https://api.moonshot.ai/v1/chat/completions",
                 "glm": "https://api.z.ai/api/paas/v4/chat/completions",
                 "gemini": "https://generativelanguage.googleapis.com/v1beta/models/test-model:generateContent",
                 "anthropic": "https://api.anthropic.com/v1/messages",
                 "openai": "https://api.openai.com/v1/responses",
                 "ollama": "http://127.0.0.1:11434/api/chat"}
        for k, endpoint in catalog.ENDPOINTS.items():
            with self.subTest(provider=k):
                p = providers.profile(profile(k))
                url = endpoint.address(p)
                if k in paths:
                    self.assertEqual(paths[k], url)
                self.assertEqual(urlsplit(url).scheme, "http" if endpoint.local else "https")
                conn = MagicMock()
                reply = conn.getresponse.return_value.__enter__.return_value
                reply.headers = {}
                reply.length = 0
                reply.status = 200
                reply.read.return_value = json.dumps(FIXTURES[endpoint.protocol]).encode()
                with patch.object(api_client, "_connect", return_value=conn):
                    result = api_client.request(p, SECRET, "Вопрос", 999, lambda: False)
                self.assertEqual(result, api_client.Answer("OK", (12, 5), False))
                conn.request.assert_called_once()
                method, path, body, headers = conn.request.call_args.args
                self.assertEqual(method, "POST")
                self.assertEqual(path, urlsplit(url).path)
                self.assertNotIn(SECRET, path + body.decode())
                self.assertIn("Вопрос", body.decode())
                data = json.loads(body)
                self.assertFalse(data.get("tools"))
                self.assertNotIn("previous_response_id", data)
                if endpoint.local:
                    self.assertNotIn(SECRET, str(headers))
                elif k in ("anthropic", "gemini", "vertex", "azure"):
                    self.assertEqual(headers[{"anthropic": "x-api-key", "gemini": "x-goog-api-key", "vertex": "x-goog-api-key",
                                              "azure": "api-key"}[k]], SECRET)
                else:
                    self.assertEqual(headers["Authorization"], ("Api-Key " if k == "yandex" else "Bearer ") + SECRET)
                if endpoint.protocol == "responses":
                    self.assertFalse(data["store"])
                    self.assertEqual(data["max_output_tokens"], 999)
                elif k == "ollama":
                    self.assertEqual(data["options"]["num_predict"], 999)
                elif k in ("gemini", "vertex"):
                    self.assertEqual(data["generationConfig"]["maxOutputTokens"], 999)
                else:
                    self.assertEqual(data["max_completion_tokens" if endpoint.protocol == "completion" else "max_tokens"], 999)
                conn.close.assert_called_once()

    def test_immutable_destination_and_private_keys(self):
        ident = profile(name="Agent", url="https://invalid.invalid", headers={"x": SECRET})
        self.assertIn(ident, registry.all_agent_ids())
        self.assertNotIn(ident, registry.cli_ids())
        self.assertTrue(server.meta()["agents"][ident]["found"])
        self.assertNotIn(SECRET, json.dumps([config.CFG, server.meta()]))
        self.assertNotIn("invalid.invalid", json.dumps(server.meta()))
        providers.configure(dict(op="edit", id=ident, daily=10))
        for field in ({"provider": "glm"}, {"resource": "other"}, {"model": "other"}):
            with self.assertRaises(ValueError):
                providers.configure(dict(op="edit", id=ident, **field))
        providers.configure(dict(op="lock", id=ident))
        self.assertFalse(providers.ready(providers.profile(ident)))
        with self.assertRaises(ValueError):
            self.start(members=[ident], mode="ask")
        providers.configure(dict(op="edit", id=ident, key=SECRET))
        providers._KEYS.clear()
        config.CFG.pop("_api")
        providers.reload_profiles()
        self.assertFalse(providers.ready(providers.profile(ident)))
        self.assertEqual(providers.profile(ident)["daily"], 10)
        providers.configure(dict(op="remove", id=ident))
        self.assertNotIn(ident, registry.all_agent_ids())
        with self.assertRaises(ValueError):
            self.start(mode="ask", members=[ident])
        self.assertFalse(self.calls)
        for f in config.storage().glob("*.json"):
            self.assertNotIn(SECRET, f.read_text("utf8"))

    def test_invalid_profiles_are_not_saved(self):
        for k, fields in [("gemini", {"model": "path/other"}), ("ollama", {"model": "x:cloud"}),
                          ("ollama", {"key": SECRET}), ("azure", {"resource": "name.invalid"}),
                          ("bedrock", {"resource": "https://x"}), ("qwen", {"resource": "a@bad"}),
                          ("openrouter", {"model": "example/demo:online"}), ("kimi", {"model": "../test"}), ("glm", {"key": SECRET + "\r\nBAD"}),
                          ("kimi", {"key": SECRET, "name": SECRET}), ("kimi", {"max_output": -1}),
                          ("kimi", {"daily": True}), ("kimi", {"cap": "0.5"}),
                          ("kimi", {"input_price": "NaN"}), ("kimi", {"input_price": "-1"})]:
            with self.subTest(k=k, fields=list(fields)), self.assertRaises(ValueError):
                profile(k, **fields)
        self.assertEqual(providers.profiles(), {})

    def test_mixed_chat_no_tools_no_paths_or_hidden_credentials(self):
        ident = profile(input_price="1", output_price="2")
        providers.set_access(self.project, dict(id=ident, level="chat", revision="default", attachments=True, git=False))
        with patch.object(api_client, "request", return_value=api_client.Answer("API reply", (12, 5), False)) as send:
            c, key = self.start("Question", members=["claude", ident], max_run=2, web=True, lang="ru",
                                attachments=[dict(kind="text", name="a.txt", content="Sample material"),
                                             dict(kind="image", name="a.png", data="iVBORw0KGgo=")])
            self.assertTrue(wait(lambda: c.paused and not c.busy))
            send.assert_called_once()
            args = send.call_args.args
            self.assertIn("Sample material", args[2])
            self.assertIn("claude reply", args[2])
            self.assertIn("Изображение пропущено", args[2])
            self.assertNotIn(str(c.project), args[2])
            self.assertNotIn(SECRET, args[2])
            self.assertEqual(c.state["spent"]["by"][ident], {"tokens": 17, "usd": 0.000022})
            self.assertEqual(providers.public_info(providers.profile(ident))["cost_today"], 0.000022)
            self.assertNotIn(SECRET, json.dumps(c.view(0)))
            self.assertNotIn(SECRET, c.json_path.read_text("utf8") + c.md_path.read_text("utf8"))
            config.CFG["work_mode"] = True
            with self.assertRaises(ValueError):
                c.start_work(ident)
            self.room.stop(key)
            restored = self.room.active(key)
            self.assertEqual(restored.view(0)["api_pending"], [ident])
            with self.assertRaises(ValueError):
                restored.turn(ident, "summary", 1)
            with self.assertRaises(ValueError):
                restored.allow_api(["wrong"])
            restored.allow_api([ident])
            restored.summarize(ident)
            self.assertTrue(wait(lambda: any(m.get("kind") == "summary" for m in restored.state["messages"])))
            self.assertEqual(send.call_count, 2)
            fork = self.room.fork(key, 0)
            self.assertEqual(self.room.peek(fork).view(0)["api_pending"], [ident])

    def test_two_servers_cannot_double_spend_the_last_daily_call(self):
        ident = profile("ollama", daily=1)
        source = """import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from tablerond import config, providers
config.SETTINGS_PATH=Path(sys.argv[2])
providers.reload_profiles()
try:
    providers.reserve(providers.profile(sys.argv[3]), 0)
    print("yes")
except ValueError as exc:
    print(exc)
"""

        def reserve(_):
            args = [sys.executable, "-I", "-B", "-c", source, str(Path(__file__).resolve().parents[1]),
                    str(config.SETTINGS_PATH), ident]
            return subprocess.check_output(args, timeout=30).strip()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(reserve, range(2))), [b"apiLimit", b"yes"])
        providers.reload_profiles()
        self.assertEqual(providers.profile(ident)["calls"], 1)

    def test_daily_reservations_test_and_arbiter(self):
        ident = profile("glm", daily=2)
        with patch.object(api_client, "request", return_value=api_client.Answer("Reply", None, False)) as call:
            c, _ = self.start(max_run=1)
            self.assertTrue(wait(lambda: c.paused))
            c.judge(ident)
            self.assertTrue(wait(lambda: any(m.get("kind") == "verdict" for m in c.state["messages"])))
            self.assertTrue(c.state["usage"][ident]["estimated"])
            self.assertTrue(runners.test_agent(ident)["ok"])
            self.assertFalse(runners.test_agent(ident)["ok"])
            self.assertEqual(call.call_count, 2)
            self.assertEqual(call.call_args.args[2], "Reply with exactly one word: OK")
            self.assertEqual(call.call_args.args[3], 512)

    def test_demo_cannot_send_or_persist_api_changes(self):
        config.CFG["demo"] = True
        ident = profile("glm")
        with self.assertRaises(ValueError):
            providers.configure(dict(op="edit", id=ident, key=SECRET))
        with patch.object(api_client, "request") as send, patch.object(clis, "probe_version") as probe:
            clis.detect_all()
            self.assertTrue(runners.test_agent(ident)["ok"])
            c, _ = self.start(members=[ident], mode="ask")
            self.assertTrue(wait(lambda: len(c.state["messages"]) > 1))
            self.assertIn("demo reply", c.state["messages"][1]["text"])
            self.assertNotIn(ident, c.state["messages"][1]["text"])
            send.assert_not_called()
            probe.assert_not_called()
        self.assertFalse((config.storage() / "api.json").exists())

    def test_parallel_spend_reservations_and_corrections(self):
        ident = profile(cap="0.05", input_price="1", output_price="1")
        p = providers.profile(ident)
        amount = providers.UNIT // 25
        def attempt(_):
            try:
                return providers.reserve(p, amount)[0]
            except ValueError:
                return None
        with ThreadPoolExecutor(8) as pool:
            wins = [day for day in pool.map(attempt, range(8)) if day]
        self.assertEqual(len(wins), 1)
        providers.settle(ident, wins[0], amount, providers.UNIT // 100)
        self.assertTrue(attempt(0))
        providers.configure(dict(op="edit", id=ident, daily=1))
        with self.assertRaises(ValueError):
            providers.reserve(p, 0)
        providers.reload_profiles()
        self.assertEqual(providers.profile(ident)["cost"], providers.UNIT // 20)

    def test_no_dispatch_above_budget_or_without_prices(self):
        ident = profile()
        c = chat.Chat(self.project, self.project, dict(members=[ident], budget={"usd": 0.01}))
        with patch.object(api_client, "request") as send:
            with self.assertRaisesRegex(ValueError, "prices"):
                api_runner.ask_api(c, "text", ident)
            providers.configure(dict(op="edit", id=ident, input_price="50", output_price="50"))
            with self.assertRaisesRegex(ValueError, "budget"):
                api_runner.ask_api(c, "text", ident)
            config.write_json(config.storage() / "api.json", {"bogus": {}})
            c.state["budget"] = {}
            with self.assertRaisesRegex(ValueError, "api.json"):
                api_runner.ask_api(c, "text", ident)
            send.assert_not_called()

    def test_uncertain_errors_keep_cost_but_rejections_release_it(self):
        ident = profile(input_price="1", output_price="2")
        with patch.object(api_client, "request", side_effect=api_client.RequestError("apiHttp", unbilled=True, status=401)):
            self.assertIn("401", runners.test_agent(ident)["error"])
            self.assertEqual(providers.profile(ident)["cost"], 0)
        with patch.object(api_client, "request", side_effect=api_client.RequestError("apiNetwork")):
            self.assertFalse(runners.test_agent(ident)["ok"])
            self.assertGreater(providers.profile(ident)["cost"], 0)
        self.assertEqual(providers.profile(ident)["calls"], 2)

    def test_transport_refuses_redirects_oversize_and_secret_echo(self):
        ident = profile()
        for status, body in [(307, b""), (401, SECRET.encode()), (200, b"x" * (api_client.MAX_RESPONSE + 1)),
                             (200, b"{}"), (200, b"NaN"), (200, b'[1]'),
                             (200, json.dumps({"choices": [{"message": {"content": SECRET}}]}).encode())]:
            conn = MagicMock()
            reply = conn.getresponse.return_value.__enter__.return_value
            reply.status, reply.headers, reply.length = status, {"Location": "https://other.invalid"}, 0
            reply.read.return_value = body
            with patch.object(api_client.network, "public_connection", return_value=conn) as connect:
                result = runners.test_agent(ident)
                self.assertFalse(result["ok"])
                self.assertNotIn(SECRET, json.dumps(result))
                connect.assert_called_once()
                if status != 200:
                    reply.read.assert_not_called()
                else:
                    reply.read.assert_called_once_with(api_client.MAX_RESPONSE + 1)

    def test_project_access_revoked_in_another_instance_during_connect(self):
        ident = profile(input_price="1", output_price="1")
        providers.set_access(self.project, dict(id=ident, revision="default", level="free", attachments=True, git=False))
        c = chat.Chat(self.project, self.project, dict(members=[ident], lang="en"))
        access = providers.rule(self.project, ident)
        c.extras[ident] = dict(access=access)
        connection = MagicMock()

        def connect(*args):
            # Simulate another server committing a change without touching the in-process cache.
            path = config.storage() / "api.json"
            records = json.loads(path.read_bytes())
            records[ident].pop("access")
            config.write_json(path, records)
            self.assertEqual(providers.rule(self.project, ident), access)
            return connection

        with patch.object(api_client, "_connect", side_effect=connect):
            with self.assertRaisesRegex(RuntimeError, "API access changed"):
                api_runner.ask_api(c, "fixture", ident)
        connection.request.assert_not_called()
        connection.close.assert_called_once()
        self.assertEqual(providers.profile(ident)["cost"], 0)
        self.assertEqual(c.state["spent"]["tokens"], 0)

    def test_lock_during_connect_prevents_late_submission(self):
        ident = profile()
        arrived, release = threading.Event(), threading.Event()
        connection = MagicMock()

        def connect(*args):
            arrived.set()
            release.wait(5)
            return connection

        with patch.object(api_client, "_connect", side_effect=connect), ThreadPoolExecutor(1) as pool:
            future = pool.submit(runners.test_agent, ident)
            try:
                self.assertTrue(arrived.wait(3))
                providers.configure(dict(op="lock", id=ident))
            finally:
                release.set()
            self.assertFalse(future.result(timeout=3)["ok"])
            self.assertTrue(wait(lambda: connection.close.called))
            connection.request.assert_not_called()

    def test_two_api_seats_share_a_small_chat_budget(self):
        ident = profile(input_price="1", output_price="1", max_output=1000)
        c = chat.Chat(self.project, self.project, dict(members=[ident, ident + "~2"], budget={"usd": 0.002}))
        arrived, release = threading.Event(), threading.Event()

        def hold(*args):
            arrived.set()
            release.wait(5)
            return api_client.Answer("done", (10, 4), False)

        with patch.object(api_client, "request", side_effect=hold) as send, ThreadPoolExecutor(1) as pool:
            first = pool.submit(api_runner.ask_api, c, "first", ident)
            try:
                self.assertTrue(arrived.wait(3))
                with self.assertRaisesRegex(ValueError, "budget"):
                    api_runner.ask_api(c, "second", ident + "~2")
            finally:
                release.set()
            self.assertEqual(first.result(timeout=3), "done")
            self.assertEqual(c.api_reserved, 0)
            send.assert_called_once()
            self.assertEqual(c.state["spent"]["usd"], 0.000014)
            self.assertEqual(chat.clean_budget({"usd": 0.002})["usd"], 0.002)

    def test_removed_profile_keeps_a_name_but_no_permissions(self):
        ident = profile()
        second = profile(model="another-model")
        self.assertNotEqual(providers.profile(ident)["name"], providers.profile(second)["name"])
        with patch.object(api_client, "request", return_value=api_client.Answer("answer", (1, 2), False)):
            c, key = self.start(members=[ident], mode="ask")
            self.assertTrue(wait(lambda: len(c.state["messages"]) > 1))
            self.room.stop(key)
        providers.configure(dict(op="remove", id=ident))
        restored = chat.Chat.load(c.dir, c.project)
        self.assertEqual(restored.name(ident), "Kimi")
        with self.assertRaises(ValueError):
            restored.allow_api([ident])
        with self.assertRaises(ValueError):
            restored.turn(ident, "turn", 1)

    def test_real_loopback_transport_and_stop(self):
        arrived, release = threading.Event(), threading.Event()
        seen = []
        class Echo(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_POST(self):
                seen.append((self.path, self.headers, self.rfile.read(int(self.headers["Content-Length"]))))
                if len(seen) == 2:
                    arrived.set()
                    release.wait(5)
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(FIXTURES["ollama"]).encode())
        local = ThreadingHTTPServer(("127.0.0.1", 0), Echo)
        threading.Thread(target=local.serve_forever, daemon=True).start()
        ident = profile("ollama")
        target = catalog.Endpoint("Ollama", f"http://127.0.0.1:{local.server_port}/api/chat", "ollama")
        try:
            with patch.dict(catalog.ENDPOINTS, ollama=target):
                self.assertTrue(runners.test_agent(ident)["ok"])
                self.assertEqual(seen[0][0], "/api/chat")
                self.assertNotIn("Authorization", seen[0][1])
                self.assertIn(b"num_predict", seen[0][2])
                c, key = self.start(members=[ident], mode="ask")
                self.assertTrue(arrived.wait(4))
                self.room.stop(key)
                c.thread.join(2)
                self.assertFalse(c.thread.is_alive())
                self.assertFalse(c.busy)
                self.assertGreater(chat.Chat.load(c.dir, c.project).state["spent"]["tokens"], 0)
        finally:
            release.set()
            local.shutdown()
            local.server_close()
