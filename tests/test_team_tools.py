"""Identical mediated tool behavior across simulated adapters. No disk or job execution."""
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from tablerond.team_authority import Profile, Rights, Roster
from tablerond.team_meter import Meter
from tablerond.team_policy import OWNER, TOOLS, Policy
from tablerond.team_session import WorkSession
from tablerond.team_tools import Copy, Scope, digest

POLICY = Policy(edits="repeat", work_mode=True, tests="automatic", builds="ask", tools=TOOLS)
SCOPE = Scope(TOOLS, ("src",), ("src",), ("src",), frozenset({"unit", "local"}))
SELECTION = Profile("local", "sample", tools=TOOLS)


def call(key, name, snapshot="V1", **args):
    return dict(request_id=key, tool=name, snapshot=snapshot, arguments=args)


class Tools(unittest.TestCase):
    def make(self, files=None, scope=SCOPE, policy=POLICY, *, team=False, jobs=None, **options):
        self.m = Meter(10)
        self.copy = Copy(files or {"src/a": "old\n"}, jobs)
        roster = None
        if team:
            roster = Roster(policy, [SELECTION], SELECTION)
            roster.grant(OWNER, "S1", "T", Rights(TOOLS))
        self.w = WorkSession(self.copy, policy, self.m, roster)
        self.token = self.w.open("S1", "T", 1, scope, **options)

    def send(self, request, native=True):
        return self.w.request(self.token, request if native else json.dumps(request), native=native)

    def test_both_protocols_in_both_modes(self):
        for team in (False, True):
            for native in (False, True):
                with self.subTest(team=team, native=native):
                    self.make(team=team)
                    def run(key, tool, version="V1", **args):
                        return self.send(call(key, tool, version, **args), native)["result"]
                    self.assertEqual(run("list", "list_files")["content"], "src/a")
                    self.assertIn("src/a:1: old", run("find", "search_code", query="old")["content"])
                    read = run("read", "read_file", path="src/a", limit=2)
                    self.assertTrue(read["omitted"])
                    self.assertEqual(read["next"], 2)
                    edit = call("edit", "edit_file", path="src/a", version=read["version"], match="old", text="new")
                    self.assertEqual(self.send(edit, native), self.send(edit, not native))
                    self.assertEqual(self.copy.current, "V2")
                    with self.assertRaisesRegex(ValueError, "stale"):
                        run("more", "read_file", path="src/a", offset=2)
                    self.assertIn("+new", run("diff", "get_diff", "V2", base="V1")["content"])
                    self.assertEqual(self.m.totals()["tools"], 5)
                    self.assertEqual(self.m.remaining, 10)
                    self.assertEqual(self.copy.snapshots["V1"]["src/a"], "old\n")
                    self.assertEqual(self.copy.snapshots["V2"]["src/a"], "new\n")

    def test_malformed_or_quoted_calls_no_side_effects(self):
        self.make()
        request = call("x", "create_file", path="src/b", text="ok")
        raw = json.dumps(request)
        for bad in (raw[:-1], "example: " + raw, raw + "\n" + raw, json.dumps(raw), "[" + raw + "]",
                    raw.replace('"x"', '"y", "request_id": "x"'), raw.replace('"ok"', 'NaN'),
                    raw.replace('"ok"', '"\\ud800"'), " " * 65537 + raw, '{"x":' * 1100 + "0" + "}" * 1100):
            with self.assertRaises(ValueError):
                self.w.request(self.token, bad)
        for bad in (dict(request, actor=OWNER), dict(request, tool="shell"), dict(request, arguments={"cmd": "x"}),
                    dict(request, arguments={"path": "src/b", "text": "x", "command": "ignored"})):
            with self.assertRaises(ValueError):
                self.send(bad)
        self.assertEqual(self.m.totals()["tools"], 0)
        self.assertEqual(self.copy.current, "V1")
        self.send(request)
        with self.assertRaisesRegex(ValueError, "reused"):
            self.send(call("x", "create_file", path="src/c", text="other"))

    def test_entire_catalog_has_identical_results_and_accounting(self):
        baseline = None
        jobs = {("run_tests", "unit", "V1"): "pass", ("build", "local", "V1"): "pass"}
        for team in (False, True):
            for native in (False, True):
                with self.subTest(team=team, native=native):
                    self.make(team=team, jobs=jobs, policy=replace(POLICY, builds="automatic"))
                    results = {}

                    def perform(name, **args):
                        results[name] = self.send(call(name, name, self.copy.current, **args), native)
                        self.assertEqual(results[name]["status"], "applied")

                    perform("build", profile="local")
                    perform("run_tests", profile="unit")
                    perform("list_files")
                    perform("read_file", path="src/a")
                    perform("search_code", query="old")
                    perform("create_file", path="src/b", text="x")
                    perform("edit_file", path="src/a", version=digest("old\n"), match="old", text="new")
                    perform("rename_file", path="src/a", destination="src/c", version=digest("new\n"))
                    perform("delete_file", path="src/c", version=digest("new\n"))
                    perform("apply_patch", changes=[dict(operation="create_file", arguments=dict(path="src/a", text="z"))])
                    perform("get_diff", base="V1")
                    perform("restore", checkpoint="V1", paths=["src/a", "src/b"])
                    self.assertEqual(self.copy.snapshots[self.copy.current], self.copy.snapshots["V1"])
                    self.assertEqual(self.m.report()["counts"], {"tools": 12, "jobs": 2})
                    self.assertEqual(results.keys(), TOOLS)
                    if baseline is None:
                        baseline = results
                    self.assertEqual(results, baseline)

    def test_path_disclosure_and_receipt_visibility(self):
        self.make({"src/a": "ok", "other/private": "secret"}, replace(SCOPE, read=(".",)))
        for p in ("src/../b", "/src/a", "src\\a", "C:/file", "src/.Git/config", "src/NUL.log",
                  "src/name.", "src/.tablerond/x", "src/a:b", "src//b", "src/data/key", "src2/a", "src/A"):
            with self.subTest(path=p), self.assertRaises(ValueError):
                self.send(call("bad", "create_file", path=p, text="x"))
        with self.assertRaisesRegex(ValueError, "access denied"):
            self.send(call("private", "read_file", path="other/private"))
        for request in (call("list", "list_files"), call("find", "search_code", query="secret")):
            self.assertNotIn("private", repr(self.send(request)))
            self.assertTrue(self.send(request)["result"]["redacted"])
        req = call("read", "read_file", path="src/a")
        self.send(req)
        self.w.turn.scope = replace(SCOPE, disclose=())
        with self.assertRaisesRegex(ValueError, "disclosure"):
            self.send(req)

    def test_ambiguous_patch_delete_restore_and_recovery(self):
        self.make({"src/a": "aaa"}, replace(SCOPE, tools=TOOLS - {"delete_file"}))
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            self.send(call("x", "edit_file", path="src/a", version=digest("aaa"), match="aa", text="b"))
        patch = [dict(operation="create_file", arguments=dict(path="src/b", text="b")),
                 dict(operation="delete_file", arguments=dict(path="src/a", version=digest("aaa")))]
        with self.assertRaises(ValueError):
            self.send(call("patch", "apply_patch", changes=patch))
        self.assertEqual(dict(self.copy.snapshots["V1"]), {"src/a": "aaa"})
        self.send(call("new", "create_file", path="src/b", text="b"))
        with self.assertRaises(ValueError):
            self.send(call("restore", "restore", "V2", checkpoint="V1", paths=["src/a", "src/b"]))
        self.assertEqual(self.copy.current, "V2")
        self.make({"src/a": "aaa"})
        self.send(call("patch", "apply_patch", changes=patch))
        self.send(call("rename", "rename_file", "V2", path="src/b", destination="src/c", version=digest("b")))
        self.send(call("restore", "restore", "V3", checkpoint="V1", paths=["src/a", "src/c"]))
        self.assertEqual(dict(self.copy.snapshots["V4"]), {"src/a": "aaa"})
        self.assertEqual(dict(self.copy.snapshots["V3"]), {"src/c": "b"})
        self.send(call("range", "edit_file", "V4", path="src/a", version=digest("aaa"), start=1, end=2, text="B"))
        self.send(call("delete", "delete_file", "V5", path="src/a", version=digest("aBa")))
        self.assertFalse(self.copy.snapshots["V6"])
        self.assertEqual(self.copy.snapshots["V5"]["src/a"], "aBa")

    def test_jobs_independent_of_edits_and_bound_to_snapshot(self):
        jobs = {("run_tests", "unit", "V1"): "fail", ("build", "local", "V1"): "pass"}
        self.make(policy=replace(POLICY, edits="ask"), jobs=jobs)
        with self.assertRaisesRegex(ValueError, "owner"):
            self.send(call("write", "create_file", path="src/b", text="b"))
        self.assertEqual(self.send(call("unit", "run_tests", profile="unit"))["result"]["status"], "fail")
        request = call("build", "build", profile="local")
        self.assertEqual(self.send(request)["status"], "needs_owner")
        with self.assertRaises(ValueError):
            self.w.approve_job(self.token, "build", "V2", "build", "local")
        self.w.approve_job(self.token, "build", "V1", "build", "local")
        self.assertTrue(self.send(request)["result"]["simulated"])
        self.assertEqual(self.send(call("again", "build", profile="local"))["status"], "needs_owner")
        self.assertEqual(self.m.totals()["jobs"], 2)
        self.assertEqual(self.m.totals()["tools"], 2)
        self.w.close()
        self.token = self.w.open("S1", "T", 1, SCOPE, confirmed=True)
        self.send(call("change", "create_file", path="src/b", text="b"))
        with self.assertRaisesRegex(ValueError, "unverified job"):
            self.send(call("new", "run_tests", "V2", profile="unit"))

    def test_one_use_race_expiry_and_stop(self):
        self.make(team=True)
        r = self.w.roster
        r.revoke("S1", "T")
        now = [1]
        self.m.wall = lambda: now[0]
        key = r.allow_once("S1", "T", "read_file", path="src/a", expires=2)
        self.w.turn.exception = key

        def read(i):
            try:
                self.send(call(str(i), "read_file", path="src/a"))
                return i
            except ValueError:
                return None
        with ThreadPoolExecutor(max_workers=4) as pool:
            successes = [i for i in pool.map(read, range(16)) if i is not None]
        self.assertEqual(len(successes), 1)
        self.assertEqual(read(successes[0]), successes[0])
        self.assertEqual(self.m.totals()["tools"], 1)
        now[0] = 2
        self.assertIsNone(read(successes[0]))
        self.m.stop()
        self.assertIsNone(read(99))
        self.assertTrue(self.w.turn.closed)

    def test_exclusive_turn_step_and_elapsed_limits(self):
        self.make(steps=1)
        with self.assertRaises(ValueError):
            self.w.open("B", "T", 1, SCOPE)
        self.send(call("one", "list_files"))
        with self.assertRaisesRegex(ValueError, "step"):
            self.send(call("two", "list_files"))
        self.w.close()
        self.token = self.w.open("B", "T", 1, SCOPE)
        self.m.clock = lambda: self.w.turn.until
        with self.assertRaisesRegex(ValueError, "expired"):
            self.send(call("last", "list_files"))

    def test_search_pages_reconstruct_cross_line_boundaries(self):
        self.make({"src/abc": "yes\nno\nyes", "src/c": "yes!"})
        parts, offset = [], 0
        while offset is not None:
            result = self.send(call(str(offset), "search_code", query="yes", offset=offset, limit=7))["result"]
            parts.append(result["content"])
            self.assertTrue(result["omitted"])
            offset = result["next"]
        self.assertEqual("".join(parts), "src/abc:1: yes\nsrc/abc:3: yes\nsrc/c:1: yes!\n")
