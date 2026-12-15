"""Parallel admission, stops and versioned owner amendments."""
import threading
from unittest.mock import patch

from test_tablerond import Base, wait
from test_team_service import seat, settings
from tablerond import team_management, team_scheduler, team_service
from tablerond.cli_updates import Updates


class Scheduling(Base):
    def setUp(self):
        super().setUp()
        self.s = team_service.Teams(self.room, Updates(demo=True))
        self.addCleanup(self.s.close)
        self.options = settings([seat(), seat("junior", "S1"), seat("middle", "S1")], project=self.pid)
        self.key = self.s.launch(dict(token=self.s.preflight(self.options)["token"]))["id"]

    def view(self):
        return self.s.view(dict(id=self.key))

    def control(self, action):
        state = self.view()
        self.s.control(dict(id=self.key, run=state["run"]["id"], revision=state["revision"], action=action))

    def batch(self, **kwargs):
        options = dict(id=self.key, revision=self.view()["revision"], calls=8, parallel=2,
                       seconds=60, reserve=0, disconnect=False, unattended=True)
        options.update(kwargs)
        ctx = team_scheduler.preview(self.s, options)
        return team_scheduler.start(self.s, dict(token=ctx["token"]))

    def finish(self):
        self.assertTrue(wait(lambda: not self.view()["run"]["active"]))
        return self.view()

    def amend(self, action, **kwargs):
        args = dict(id=self.key, revision=self.view()["revision"], action=action, reason="owner", **kwargs)
        plan = team_management.preview(self.s, args)
        return team_management.apply(self.s, dict(token=plan["token"]))

    def test_worker_wave_parallel_barrier_and_no_auto_accept(self):
        barrier = threading.Barrier(2)
        original = team_service.sample

        def sample(run, key, mode):
            if mode == "contribute":
                barrier.wait(timeout=3)
            return original(run, key, mode)

        with patch.object(team_service, "sample", side_effect=sample):
            result = self.batch()
            state = self.finish()
        self.assertEqual(len(state["run"]["attempts"]), 4)
        self.assertEqual(state["run"]["remaining"], 16)
        self.assertTrue(state["delivery"]["ready"])
        self.assertFalse(state["delivery"]["accepted"])
        self.assertFalse(team_scheduler.heartbeat(self.s, dict(heartbeat=result["heartbeat"]))["active"])

    def test_reserve_milestone_and_exact_wave(self):
        self.batch(until="plan")
        self.assertEqual(self.finish()["usage"]["calls"], 1)
        self.batch(calls=2, reserve=1)
        self.assertEqual(self.finish()["usage"]["calls"], 2)
        self.batch(unattended=False)
        self.assertEqual(self.finish()["usage"]["calls"], 3)
        self.assertIsNone(self.view()["delivery"])

    def test_stop_does_not_wait_for_reply(self):
        started, release = threading.Event(), threading.Event()

        def sample(*args):
            started.set()
            release.wait(5)
            return '{"report":"late"}'

        with patch.object(team_service, "sample", side_effect=sample):
            self.batch()
            self.assertTrue(started.wait(2))
            self.control("stop")
            self.assertEqual(self.view()["run"]["status"], "stopped")
            release.set()
            self.assertIsNone(self.finish()["run"]["plan"])
        self.assertEqual(self.view()["usage"]["calls"], 1)

    def test_dag_constraints_and_holds(self):
        self.amend("staff", seat="S2", parent="S1", grade="junior", profile="demo-review", task="new", after=["S3"])
        with self.assertRaisesRegex(ValueError, "teamCycle"):
            self.amend("staff", seat="S3", parent="S1", grade="middle", profile="demo-local", task="cycle", after=["S2"])
        self.amend("hold", seat="S1", scope="subtree", release=False)
        self.assertFalse(self.view()["ready"])
        self.amend("hold", seat="S1", scope="subtree", release=True)
        self.batch(calls=1)
        self.assertEqual(self.finish()["ready"], [("S3", "contribute")])
        self.amend("limits", seats=3, hires=1, depth=2, reports=2, returns=0)
        with self.assertRaises(ValueError):
            self.amend("staff", seat="", parent="S1", grade="junior", profile="demo-review", task="extra", after=[])
        self.batch()
        self.assertTrue(self.finish()["delivery"]["ready"])
        self.amend("requirements", objective="new", exclusions="", criteria=["changed"])
        self.assertIsNone(self.view()["delivery"])
        self.assertEqual(self.view()["usage"]["calls"], 4)


    def test_memory_visibility_correction_and_removal(self):
        from tablerond import team_memory, team_reports

        def update(action, **kw):
            data = dict(id=self.key, revision=self.view()["revision"], action=action, **kw)
            plan = team_memory.preview(self.s, data)
            team_memory.apply(self.s, dict(token=plan["token"]))
            return self.view()["run"]

        entry = dict(kind="hypothesis", scope="participant", seat="S2", text="unverified claim", evidence="test",
                     confidence="low", conditions="", expires=None)
        run = update("add", entry=entry)
        self.assertNotIn(entry["text"], team_reports.prompt(run, "S1", "plan"))
        self.assertEqual(team_memory.visible(run, "S2")[0]["text"], entry["text"])
        run = update("replace", key=run["memory"][0]["id"], entry=dict(entry, text="corrected"))
        self.assertNotIn("unverified claim", str(run))
        run = update("clear", scope="participant")
        self.assertFalse(team_memory.visible(run, "S2"))
        self.assertNotIn("corrected", str(run))

    def test_forecast_does_not_invent_observations_or_double_count_parallel_time(self):
        from tablerond import team_analytics
        self.assertIsNone(self.view()["analytics"]["latest"]["cost"])
        self.batch()
        state = self.finish()
        self.assertEqual(state["analytics"]["actual"]["calls"], 4)
        self.assertEqual(sum(m["calls"] for m in state["analytics"]["groups"]["purpose"].values()), 4)
        stats = team_analytics.metrics([dict(started=1, finished=8), dict(started=4, finished=10),
                                        dict(usage=dict(sent=False))])
        self.assertEqual((stats["participantSeconds"], stats["activeSeconds"]), (13, 9))
        self.assertEqual(stats["unpriced"], 2)



    def test_no_unversioned_mandate_or_amendment(self):
        with self.assertRaises(ValueError):
            self.batch(revision=None)
        with self.assertRaises(ValueError):
            team_management.preview(self.s, dict(id=self.key, revision=None, action="hold", reason="hold",
                                                 seat="S1", scope="subtree", release=False))

    def test_private_context_disables_unattended_forwarding_and_replacement_access(self):
        from tablerond import team_memory
        entry = dict(kind="decision", scope="participant", seat="S2", text="private", evidence="test",
                     confidence="low", conditions="", expires=None)
        plan = team_memory.preview(self.s, dict(id=self.key, revision=self.view()["revision"], action="add", entry=entry))
        team_memory.apply(self.s, dict(token=plan["token"]))
        run = self.view()["run"]
        self.assertFalse(team_memory.visible(run, "S1"))
        self.assertEqual(team_memory.inputs(run, "S1")[-1]["category"], "derived")
        with self.assertRaisesRegex(ValueError, "batchConsent"):
            self.batch()
        self.amend("staff", seat="S2", parent="S1", grade="junior", profile="demo-review", task="next", after=[])
        self.assertFalse(team_memory.visible(self.view()["run"], "S2"))



    def test_next_wave_space_failure_preserves_settled_receipts(self):
        original = self.s.store.save
        reservations = []
        def save(team, **kwargs):
            if kwargs.get("reserve"):
                reservations.append(1)
                if len(reservations) == 2:
                    raise ValueError("teamSpace")
            return original(team, **kwargs)
        with patch.object(self.s.store, "save", side_effect=save):
            self.batch()
            view = self.finish()
        run = view["run"]
        self.assertEqual(run["status"], "paused")
        self.assertEqual(run["mandates"][-1]["reason"], "teamSpace")
        self.assertTrue(run["plan"])
        self.assertEqual(run["remaining"], 19)
        self.assertEqual(view["usage"]["calls"], 1)
        self.assertEqual(run["attempts"][0]["status"], "submitted")
