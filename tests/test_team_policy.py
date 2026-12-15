"""Offline acceptance checks for mandate combinations, review and metering."""
import itertools
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from unittest.mock import patch

from tablerond.team_meter import Meter
from tablerond.team_policy import (JOB_MODES, OWNER, PRESETS, TOOLS, Identity, Policy, Review,
                                   ineligible, preflight)
from tablerond.team_review import Candidate, Delivery, Round

AUTHOR = Identity("S1", "writers", model="a", provider="A")
AUDIT = tuple(Identity(f"A{i}", role="auditor", model=f"b{i}", provider=f"B{i}") for i in range(3))
CANDIDATE = Candidate("V1", frozenset({"code", "report"}), frozenset({"negative"}), (AUTHOR,))


class Mandate(unittest.TestCase):
    def test_all_486_configurations(self):
        reviews = [Review()] + [Review(s, n, frozenset({"code"}) if s == "selected" else frozenset())
                                for s in ("selected", "all") for n in range(1, 5)]
        count = 0
        for preset, edits, tests, builds, review in itertools.product(
                PRESETS, ("ask", "repeat"), JOB_MODES, JOB_MODES, reviews):
            count += 1
            policy = Policy(preset, edits, tests, builds, review, True, TOOLS)
            with self.subTest(policy=policy):
                needed = ["edit_file", "run_tests", "build"]
                result = preflight(policy, CANDIDATE.categories, (AUTHOR,), AUDIT, required_tools=needed,
                                   enforced=TOOLS, isolated=True, jobs={"run_tests", "build"})
                self.assertEqual(result["level"], review.level)
                self.assertEqual(len(result["panel"]), 2 if review.level == 4 else int(review.level > 0))
                modes = [("write_turn", edits), ("run_tests", tests), ("build", builds)]
                self.assertEqual(result["prompts"], tuple(k for k, v in modes if v == "ask"))
                self.assertEqual(result["blocked"], tuple("disabled:" + k for k, v in modes if v == "disabled"))
                self.assertEqual(review.required({"report"}), review.level if review.scope == "all" else 0)
                bad = preflight(policy, {"code"}, (AUTHOR,), required_tools=needed)
                self.assertIn("unverified:edit_file", bad["blocked"])
                self.assertEqual("independent_review" in bad["blocked"], bool(review.level))
                self.assertEqual(replace(policy, staffing="delegated").review, review)
        self.assertEqual(count, 486)

    def test_off_by_default_and_independent_job_modes(self):
        p = Policy(tests="automatic", builds="ask", tools=TOOLS)
        self.assertEqual(p.tool_mode("edit_file"), "disabled")
        checks = preflight(p, {"report"}, (AUTHOR,), required_tools=["run_tests", "build"], enforced=TOOLS,
                           isolated=True, jobs={"build"})
        self.assertEqual(checks["blocked"], ("missing_profile:run_tests",))
        self.assertEqual(checks["prompts"], ("build",))
        for kw in (dict(seats=0), dict(hires=False), dict(tools={"exec"}), dict(edits="yes"), dict(work_mode=1)):
            with self.assertRaises(ValueError):
                Policy(**kw)
        for kw in (dict(level=1), dict(scope="selected", level=2), dict(scope="all", level=True),
                   dict(rule="fixed"), dict(scope="all", level=5)):
            with self.assertRaises(ValueError):
                Review(**kw)

    def test_owner_group_identity_and_cap(self):
        p = Policy(review=Review("all", 1), seats=1)
        owner = Identity(OWNER, role="owner")
        self.assertEqual(preflight(p, {"code"}, (AUTHOR,), (owner,))["prompts"], ("owner_review",))
        for level in (2, 3, 4):
            q = replace(p, review=Review("all", level))
            self.assertIn("independent_review", preflight(q, {"code"}, (AUTHOR,), (owner, *AUDIT))["blocked"])
        self.assertEqual(ineligible(p.review, 1, (AUTHOR,), replace(AUTHOR, model="other")), "identity")
        self.assertEqual(ineligible(p.review, 2, (AUTHOR,), Identity("X", "writers")), "outside_group")
        self.assertEqual(ineligible(p.review, 3, (AUTHOR,), Identity("X", "other")), "auditor")
        self.assertEqual(ineligible(p.review, 1, (AUTHOR,), Identity("X", role="expert")), "auditor")
        strict = Review("all", 4, organizational=True, blind=True, different_provider=True,
                        different_model=True, distinct_models=True, distinct_providers=True)
        for kw, reason in [(dict(access=False), "disclosure"), (dict(ancestors=("S1",)), "reporting_line"),
                           (dict(fresh=False), "blind_context"), (dict(provider=None), "provider"),
                           (dict(model="a"), "model"), (dict(provider="B0"), "provider")]:
            self.assertEqual(ineligible(strict, 4, (AUTHOR,), replace(AUDIT[1], **kw), AUDIT[:1]), reason)


class Reviews(unittest.TestCase):
    def test_majority_dissent_and_critical_hold_survive_new_round(self):
        delivery = Delivery()
        review = Review("all", 4)
        delivery.start(OWNER, CANDIDATE, review, AUDIT)
        panel = delivery.current
        finding = delivery.flag("A2", "V1", "negative", "failure")
        panel.vote("A0", "V1", "approve", "ok")
        panel.vote("A1", "V1", "approve", "ok")
        self.assertEqual(panel.tally(), "pending")
        panel.vote("A2", "V1", "return", "failure")
        self.assertEqual(panel.tally(), "approved")
        with self.assertRaises(ValueError):
            panel.vote("A2", "V1", "approve", "changed")
        delivery.check("V1", "negative", "pass", "unit")
        self.assertFalse(delivery.status()["ready"])
        delivery.start(OWNER, replace(CANDIDATE, version="V2"), review, AUDIT[:2])
        self.assertEqual(delivery.status()["holds"], [finding])
        self.assertEqual(delivery.status()["missing"], ["negative"])
        self.assertEqual(panel.votes["A2"][0], "return")
        for who in ("A0", "A1"):
            delivery.current.vote(who, "V2", "approve", "retested")
        with self.assertRaises(ValueError):
            delivery.resolve("S1", "V2", finding, "trust me")
        delivery.resolve("A1", "V2", finding, "reproduced before, fixed now")
        delivery.check("V2", "negative", "pass", "unit")
        self.assertTrue(delivery.status()["ready"])
        for actor, version in (("S1", "V2"), (OWNER, "V1")):
            with self.assertRaises(ValueError):
                delivery.accept(actor, version)
        delivery.accept(OWNER, "V2")
        self.assertEqual(delivery.status()["accepted"], "V2")

    def test_tie_is_not_waiver(self):
        d = Delivery()
        d.start(OWNER, CANDIDATE, Review("all", 4), AUDIT[:2])
        d.check("V1", "negative", "pass", "test")
        f = d.flag("A1", "V1", "negative", "problem")
        d.current.vote("A0", "V1", "approve", "ok")
        d.current.vote("A1", "V1", "return", "problem")
        self.assertEqual(d.current.tally(), "owner")
        d.current.decide(OWNER, "V1", "approved", "reviewed evidence")
        with self.assertRaises(ValueError):
            d.accept(OWNER, "V1")
        d.resolve(OWNER, "V1", f, "known risk", waive=True)
        self.assertEqual(d.status()["waived"], [f])
        self.assertTrue(d.status()["ready"])
        d.start(OWNER, replace(CANDIDATE, version="V2"), Review())
        self.assertEqual(d.status()["waived"], [])
        self.assertEqual(d.status()["holds"], [f])

    def test_fixed_advisory_unanimity_arbitration(self):
        for review, result in [(Review("all", 4, rule="fixed", threshold=1), "approved"),
                               (Review("all", 4, rule="unanimous"), "returned"),
                               (Review(rule="advisory"), "owner"),
                               (Review("all", 4, rule="arbitration"), "arbitrator")]:
            panel = Round(CANDIDATE, review, AUDIT[:2], AUDIT[2] if result == "arbitrator" else None)
            panel.vote("A0", "V1", "approve", "ok")
            panel.vote("A1", "V1", "return", "no")
            self.assertEqual(panel.tally(), result)
            if result == "arbitrator":
                panel.decide("A2", "V1", "returned", "confirmed")
                with self.assertRaises(ValueError):
                    panel.decide("A2", "V1", "approved", "changed")
        with self.assertRaises(ValueError):
            Round(CANDIDATE, Review("all", 3, rule="advisory"), AUDIT)
        panel = Round(CANDIDATE, Review("all", 4), AUDIT[:2])
        panel.vote("A1", "V1", "unverified", "no access")
        panel.vote("A0", "V1", "approve", "yes")
        self.assertEqual(panel.tally(), "pending")


class Accounting(unittest.TestCase):
    def test_last_dispatch_and_duplicate(self):
        with patch.dict("tablerond.team_meter.CFG", max_run=1):
            m = Meter()

        def attempt(key):
            try:
                return m.begin(key, "S", "T", "cli")
            except ValueError:
                return False
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(attempt, range(16))), 1)
        key = next(iter(m.records))
        self.assertFalse(attempt(key))
        self.assertFalse(attempt("followup"))
        self.assertTrue(m.finish(key))
        self.assertEqual(m.report()["unknown"]["invocations"], 1)
        self.assertEqual(m.remaining, 0)
        with self.assertRaises(ValueError):
            m.resume()
        m.resume(2)
        m.begin("local", "S", "T", "tools")
        self.assertEqual(m.remaining, 2)

    def test_strict_bounds_uncertain_charge_and_subtree(self):
        m = Meter(None, caps={"tokens": 100, "invocations": 3}, subtrees={"S1": {"tokens": 50}})
        with self.assertRaisesRegex(ValueError, "unenforceable"):
            m.begin("a", "child", "T", "cli", bounds={"tokens": 1})
        m.begin("a", "child", "T", "api", bounds={"tokens": 40, "invocations": 1}, ancestors=("S1",))
        self.assertFalse(m.finish("a", uncertain=True))
        self.assertEqual(m.report()["pending"], ["a"])
        with self.assertRaisesRegex(ValueError, "exhausted"):
            m.begin("b", "S1", "T", "api", bounds={"tokens": 15, "invocations": 1})
        actual = {"tokens": 30, "invocations": 1}
        m.finish("a", measured=actual, estimated={"micro_usd": 12})
        self.assertFalse(m.finish("a", measured=actual, estimated={"micro_usd": 12}))
        self.assertEqual(m.report()["estimated"], {"micro_usd": 12})
        m.begin("b", "S1", "T", "api", bounds={"tokens": 15, "invocations": 1})
        self.assertEqual(m.totals(subtree="S1")["tokens"], 45)

    def test_completion_reserve_and_busy_slot(self):
        m = Meter(None, caps={"dispatches": 2}, concurrent=1, reserves={"review": {"dispatches": 1}})
        m.begin("1", "manager", "T", "api")
        with self.assertRaisesRegex(ValueError, "busy"):
            m.begin("2", "worker", "T", "api")
        m.finish("1")
        with self.assertRaisesRegex(ValueError, "protected"):
            m.begin("2", "worker", "T", "api")
        m.begin("3", "auditor", "T", "api", purpose="review")
        self.assertEqual(m.reason, "capacity")
        self.assertTrue(m.finish("3"))

    def test_monotonic_duration_deadline_milestone_stop(self):
        times = [1, 20]
        m = Meter(5, duration=10, deadline=100, milestone="spec", clock=lambda: times[0], wall=lambda: times[1])
        times[0] = 4
        m.reached("spec")
        self.assertEqual(m.reason, "milestone")
        times[0] = 200
        m.resume()
        self.assertEqual(m.active_time(), 3)
        m.begin("last", "S", "T", "api")
        times[1] = 101
        self.assertEqual(m.refresh(), "deadline")
        self.assertTrue(m.finish("last"))
        with self.assertRaises(ValueError):
            m.resume()
        m = Meter(None, duration=2, clock=lambda: times[0])
        times[0] += 2
        self.assertEqual(m.refresh(), "duration")
        m = Meter()
        m.begin("one", "S", "T", "api")
        m.stop()
        self.assertFalse(m.finish("one", measured={"tokens": 7}))
        self.assertEqual(m.report()["measured"], {"tokens": 7})
        with self.assertRaises(ValueError):
            m.resume(10)
