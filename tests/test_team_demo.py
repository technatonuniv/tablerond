"""Exercise the same demo handler as the page, including every prompt and explicit continuation."""
import itertools
import json
import unittest
from unittest.mock import patch

from test_transport import post_json
from tablerond import access, config, server
from tablerond.server import routes
from tablerond.team_demo import simulate
from tablerond.team_policy import JOB_MODES, PRESETS

OPTIONS = dict(scenario="code", staffing="supervised", edits="ask", tests="ask", builds="ask",
               review="all", level=4, seats=5, allowance=1)


class Demo(unittest.TestCase):
    def test_local_route_requires_both_proofs_and_fails_closed_outside_demo(self):
        for enabled in (False, True):
            with patch.dict(config.CFG, demo=enabled):
                httpd = server.serve(None, 0)
            try:
                port, key = httpd.server_port, httpd.key
                proof = {"Cookie": access.set_cookie(port, key).split(";")[0], access.HEADER: access.api_token(key)}
                route = "/api/team/simulate"
                for headers, expected in (({}, 403), ({"Cookie": proof["Cookie"]}, 403),
                                          ({**proof, "Origin": "https://other.invalid"}, 403),
                                          ({**proof, "Host": "other.invalid"}, 403),
                                          (proof, 200 if enabled else 404)):
                    status, raw = post_json(port, route, headers, dict(OPTIONS, decisions=["start"]))
                    self.assertEqual(status, expected)
                    if expected == 200:
                        self.assertNotIn(key.encode(), raw)
                        self.assertEqual(json.loads(raw)["next"], "continue")
                if enabled:
                    status, raw = post_json(port, route, proof, dict(OPTIONS, decisions=["x" * 17000]))
                    self.assertEqual(status, 400)
                    self.assertIn(b"request too large", raw)
            finally:
                httpd.shutdown()
                httpd.server_close()

    def play(self, **kw):
        choices = []
        data = dict(OPTIONS, decisions=choices, **kw)
        previous = 0
        while len(choices) <= 32:
            result = simulate(data)
            calls = result["usage"]["counts"].get("dispatches", 0)
            self.assertGreaterEqual(calls, previous)
            previous = calls
            if result["next"] in ("done", "blocked"):
                return choices, result
            choices.append(result["next"])
        self.fail("demo did not terminate")

    def test_handler_only_in_demo_and_rejects_unexpected_input(self):
        for enabled in (False, True):
            with patch.dict(config.CFG, demo=enabled):
                _, post = routes(None)
                self.assertEqual("/api/team/simulate" in post, enabled)
        for kw in (dict(path="no"), dict(decisions=["accept"]), dict(review="optional"), dict(seats=True),
                   dict(allowance=0), dict(decisions=["start", "write_turn"]), dict(decisions=["continue"] * 33)):
            with self.assertRaises(ValueError):
                simulate({**OPTIONS, "decisions": [], **kw})

    def test_decisions_and_limit(self):
        choices, result = self.play()
        self.assertEqual([c for c in choices if c != "continue"],
                         ["start", "staff", "write_turn", "run_tests", "build", "appoint", "accept"])
        self.assertEqual(choices.count("continue"), 9)
        self.assertEqual(result["delivery"]["accepted"], "V2")
        self.assertEqual(result["steps"][-4:], ["approve", "approve", "return", "accepted"])
        self.assertIn("+timeout = 300", result["diff"])
        self.assertEqual(result["usage"]["counts"]["jobs"], 2)
        self.assertEqual(self.play(seats=4)[1]["next"], "blocked")

    def test_every_configuration_completes_on_synthetic_data(self):
        reviews = [("optional", 0)] + list(itertools.product(("selected", "all"), range(1, 5)))
        for preset, edits, tests, builds, (review, level) in itertools.product(
                PRESETS, ("ask", "repeat"), JOB_MODES, JOB_MODES, reviews):
            choices, result = self.play(staffing=preset, edits=edits, tests=tests, builds=builds,
                                        review=review, level=level, allowance=20)
            self.assertEqual(result["next"], "done")
            self.assertEqual("staff" in choices, preset == "supervised")
            self.assertEqual("write_turn" in choices, edits == "ask")
            self.assertEqual("run_tests" in choices, tests == "ask")
            self.assertEqual("build" in choices, builds == "ask")
            self.assertEqual("owner_review" in choices, level == 1)
            self.assertEqual("appoint" in choices, level > 1)
            self.assertEqual(result["usage"]["counts"].get("jobs", 0),
                             int(tests != "disabled") + int(builds != "disabled"))

    def test_tie_and_critical_risk_are_separate_from_acceptance(self):
        for panel, gate, seats in (("critical", "waive", 5), ("tie", "tie", 4)):
            decisions, result = self.play(panel=panel, allowance=20, seats=seats)
            self.assertEqual(decisions[-2:], [gate, "accept"])
            options = dict(OPTIONS, panel=panel, allowance=20, seats=seats)
            before = simulate(dict(options, decisions=decisions[:-2]))
            self.assertFalse(before["delivery"]["ready"])
            self.assertEqual(before["delivery"]["review"], "approved" if panel == "critical" else "owner")
            self.assertEqual(before["delivery"]["holds"], ["F1"] if panel == "critical" else [])
            with self.assertRaisesRegex(ValueError, "stale"):
                simulate(dict(options, decisions=decisions[:-2] + ["accept"]))
            self.assertEqual(result["delivery"]["waived"], ["F1"] if panel == "critical" else [])

    def test_solo_report_uses_no_tools(self):
        choices, result = self.play(scenario="report", review="selected", seats=1, allowance=3)
        self.assertEqual(choices, ["start", "accept"])
        self.assertEqual(result["seats"], 1)
        self.assertEqual(result["delivery"]["review"], "not_required")
        self.assertEqual(result["usage"]["counts"], {"api": 1, "dispatches": 1, "management": 1})
        self.assertEqual(self.play(scenario="report", review="all", level=1, seats=1, allowance=3)[0],
                         ["start", "owner_review", "accept"])
