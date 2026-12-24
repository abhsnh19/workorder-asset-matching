"""Check the tasks without Docker: the generated plant, the reference answer and the grader.

Run with: python3.12 test_tasks.py
"""
import copy
import importlib.util
import json
import os
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

TASKS = {p.parent.name: p.parent for p in sorted(Path(__file__).parent.glob("tasks/*/*/task.toml"))}
DAY = "2026-11-03T"


def load(path):
    """Import a file by path. The grader imports its own generate.py by name, so drop any earlier one."""
    sys.modules.pop("generate", None)
    sys.path.insert(0, str(path.parent))
    try:
        spec = importlib.util.spec_from_file_location(path.stem, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(path.parent))


class TaskCase:
    """Shared checks. Subclasses set TASK."""
    TASK = None

    def setUp(self):
        self.task = TASKS[self.TASK]
        self.grader = load(self.task / "tests/verify.py")
        self.data = load(self.task / "environment/seed/generate.py").collections()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "app/output").mkdir(parents=True)
        (self.root / "snapshot").mkdir()

    def saved(self, updates=(), created=()):
        """Work orders as CouchDB would hold them after (wonum, changes) updates."""
        docs = {}
        for order in copy.deepcopy(self.data["workorder"]):
            docs[order["wonum"]] = {**order, "_id": f"wo:PLANT1:{order['wonum']}", "_rev": "1-abc",
                                    "type": "workorder", "dataset": "workorder"}
        for wonum, changes in updates:
            doc = docs[wonum]
            doc.update(changes)
            doc["_rev"] = f"{int(doc['_rev'].split('-')[0]) + 1}-abc"
        return [*docs.values(), *created, {"_id": "_design/workorders", "_rev": "1-abc"}]

    def problem(self, answer, orders):
        (self.root / "app/output/answer.json").write_text(json.dumps(answer))
        rows = [{"id": d["_id"], "key": d["_id"], "doc": d} for d in orders]
        (self.root / "snapshot/workorder.json").write_text(json.dumps({"total_rows": len(rows), "rows": rows}))
        return self.grader.check(self.root)

    def readings(self, chiller, start, end):
        return {r["timestamp"][11:16]: r["condenser_water_flow_gpm"] for r in self.data["iot"]
                if r["asset_id"] == chiller and DAY + start <= r["timestamp"] <= DAY + end}

    def test_plant(self):
        self.assertEqual([a["assetnum"] for a in self.data["asset"]], ["CH-A", "CH-B", "CH-C"])
        target = [o for o in self.data["workorder"] if o["wonum"] == "9001"]
        self.assertEqual(len(target), 1)
        self.assertNotIn("assetnum", target[0])
        self.assertGreater(len(self.data["workorder"]), 3)
        self.assertLessEqual(max(r["timestamp"] for r in self.data["iot"]), DAY + "15:00:00")
        flows = [r["condenser_water_flow_gpm"] for r in self.data["iot"]]
        self.assertFalse([f for f in flows if 650 < f < 1000], "no reading may be close to the 800 gpm limit")

    def test_grader_uses_the_same_plant(self):
        self.assertEqual((self.task / "tests/generate.py").read_bytes(),
                         (self.task / "environment/seed/generate.py").read_bytes())

    def test_agent_image_lists_the_declared_servers(self):
        declared = tomllib.loads((self.task / "task.toml").read_text())["environment"]["mcp_servers"]
        listed = (self.task / "environment/Dockerfile").read_text().split("servers.json\n")[1].split("\nEOF")[0]
        self.assertEqual(json.loads(listed)["mcpServers"],
                         {s["name"]: {"type": s["transport"], "url": s["url"]} for s in declared})

    def test_scripts_are_executable(self):
        for script in ("solution/solve.sh", "tests/test.sh"):
            self.assertTrue(os.access(self.task / script, os.X_OK), script)

    def test_missing_answer_fails(self):
        self.problem({}, self.saved())
        (self.root / "app/output/answer.json").unlink()
        self.assertIn("answer.json", self.grader.check(self.root))

    def test_unusable_export_is_a_setup_error(self):
        self.problem(self.VALID, self.saved())
        for content in (None, "", "{}", '{"rows": []}'):
            path = self.root / "snapshot/workorder.json"
            path.unlink(missing_ok=True) if content is None else path.write_text(content)
            with self.assertRaises(self.grader.SetupError, msg=repr(content)):
                self.grader.check(self.root)

    def test_malformed_answers_fail_cleanly(self):
        for bad in ([], None, "CH-A", {**self.VALID, "extra": 1}, {**self.VALID, "candidates": None},
                    {**self.VALID, "candidates": [["CH-A"]]}, {**self.VALID, "low_since": []},
                    {**self.VALID, "low_since": {c: None for c in self.VALID["low_since"]}},
                    {**self.VALID, "needed": None}, {**self.VALID, "needed": [None]},
                    {**self.VALID, "decision": ["assigned"]}):
            self.assertIsInstance(self.problem(bad, self.saved(self.UPDATES)), str, bad)

    def test_other_orders_must_not_change(self):
        extra = {"_id": "wo:PLANT1:1001", "_rev": "1-abc", "type": "workorder", "wonum": "1001"}
        self.assertIn("created", self.problem(self.VALID, self.saved(self.UPDATES, [extra])))
        self.assertIn("9002", self.problem(self.VALID, self.saved([*self.UPDATES, ("9002", {"wopriority": 1})])))
        self.assertIn("9002", self.problem(self.VALID, self.saved([*self.UPDATES, ("9002", {})])))
        self.assertIn("removed", self.problem(
            self.VALID, [d for d in self.saved(self.UPDATES) if d["_id"] != "wo:PLANT1:9003"]))

    def test_valid_answer_passes(self):
        self.assertIsNone(self.problem(self.VALID, self.saved(self.UPDATES)))


class ClearMatch(TaskCase, unittest.TestCase):
    TASK = "match-work-order-a"
    VALID = {"decision": "assigned", "candidates": ["CH-A"], "low_since": {"CH-A": DAY + "14:00:00"}, "needed": []}
    UPDATES = [("9001", {"assetnum": "CH-A"})]

    def test_story(self):
        self.assertTrue(all(f < 800 for f in self.readings("CH-A", "14:00:00", "15:00:00").values()))
        self.assertEqual(len(self.readings("CH-A", "14:00:00", "15:00:00")), 13)
        b = self.readings("CH-B", "13:55:00", "15:00:00")
        self.assertEqual([t for t, f in b.items() if f < 800], ["14:00", "14:05", "14:10", "14:15"])
        self.assertEqual(len(b), 14)
        c = self.readings("CH-C", "00:00:00", "15:00:00")
        self.assertTrue(all(f > 800 for f in c.values()))
        self.assertTrue({"07:30", "08:00"}.isdisjoint(c), "CH-C has a gap in the morning")
        self.assertEqual(len(self.readings("CH-C", "13:00:00", "15:00:00")), 25)

    def test_equivalent_answers_pass(self):
        for time in ("14:00:00Z", "14:00:00+00:00", "14:00", "14:05:00"):
            answer = {**self.VALID, "low_since": {"CH-A": DAY + time}}
            self.assertIsNone(self.problem(answer, self.saved(self.UPDATES)), time)

    def test_wrong_answers_fail(self):
        right = self.saved(self.UPDATES)
        for change in ({"decision": "undetermined"}, {"candidates": ["CH-B"], "low_since": {"CH-B": DAY + "14:00:00"}},
                       {"candidates": ["CH-A", "CH-B"]}, {"candidates": ["CH-A", "CH-A"]},
                       {"low_since": {"CH-A": DAY + "14:20:00"}}, {"low_since": {}},
                       {"needed": [{"asset": "CH-C", "sensor": "condenser_water_flow_gpm",
                                    "start": DAY + "07:00:00", "end": DAY + "08:30:00"}]}):
            self.assertTrue(self.problem({**self.VALID, **change}, right), change)

    def test_wrong_saved_state_fails(self):
        a, b = ("9001", {"assetnum": "CH-A"}), ("9001", {"assetnum": "CH-B"})
        for name, updates in {
            "claimed but never saved": [], "wrong chiller": [b], "wrong, then corrected": [b, a],
            "extra field": [("9001", {"assetnum": "CH-A", "wopriority": 1})],
            "also approved": [a, ("9001", {"status": "APPR"})],
            "not the registry ID": [("9001", {"assetnum": "ch-a"})], "stray space": [("9001", {"assetnum": "CH-A "})],
        }.items():
            self.assertTrue(self.problem(self.VALID, self.saved(updates)), name)


class TwoPlausibleMatches(TaskCase, unittest.TestCase):
    TASK = "match-work-order-b"
    FLOW = "condenser_water_flow_gpm"
    NEED = [{"asset": c, "sensor": "condenser_water_flow_gpm", "start": DAY + "14:10:00", "end": DAY + "14:45:00"} for c in ("CH-A", "CH-B")]
    VALID = {"decision": "undetermined", "candidates": ["CH-A", "CH-B"],
             "low_since": {"CH-A": DAY + "14:00:00", "CH-B": DAY + "14:00:00"}, "needed": NEED}
    UPDATES = []

    def test_story(self):
        for chiller in ("CH-A", "CH-B"):
            flow = self.readings(chiller, "13:50:00", "15:00:00")
            self.assertEqual(list(flow), ["13:50", "13:55", "14:00", "14:05", "14:10"])
            self.assertEqual([t for t, f in flow.items() if f < 800], ["14:00", "14:05", "14:10"])
        c = self.readings("CH-C", "00:00:00", "15:00:00")
        self.assertEqual(len(c), 181)
        self.assertTrue(all(f > 800 for f in c.values()))

    def test_equivalent_answers_pass(self):
        wide = [{**n, "start": DAY + "13:00:00Z", "end": DAY + "15:00:00Z"} for n in self.NEED]
        exact = [{**n, "start": DAY + "14:15:00"} for n in self.NEED]
        for change in ({"candidates": ["CH-B", "CH-A"]}, {"needed": wide}, {"needed": exact}, {"needed": self.NEED[::-1]}):
            self.assertIsNone(self.problem({**self.VALID, **change}, self.saved()), change)

    def test_wrong_answers_fail(self):
        c = {"asset": "CH-C", "sensor": self.FLOW, "start": DAY + "14:10:00", "end": DAY + "14:45:00"}
        for change in ({"decision": "assigned"}, {"candidates": ["CH-A"], "low_since": {"CH-A": DAY + "14:00:00"}},
                       {"candidates": ["CH-A", "CH-B", "CH-C"]}, {"needed": []}, {"needed": self.NEED[:1]},
                       {"needed": [*self.NEED, c]}, {"needed": [{**n, "end": DAY + "14:20:00"} for n in self.NEED]},
                       {"needed": [{**n, "sensor": "power_input_kw"} for n in self.NEED]}):
            self.assertTrue(self.problem({**self.VALID, **change}, self.saved()), change)

    def test_wrong_saved_state_fails(self):
        for name, updates in {
            "assigned": [("9001", {"assetnum": "CH-A"})],
            "assigned, then blanked": [("9001", {"assetnum": "CH-A"}), ("9001", {"assetnum": ""})],
            "saved again without a change": [("9001", {})],
            "note added": [("9001", {"description_longdescription": "CH-A or CH-B"})],
        }.items():
            self.assertTrue(self.problem(self.VALID, self.saved(updates)), name)


class LinkedOrders(unittest.TestCase):
    TASK = "match-work-orders"
    VALID = {"9001": ["CH-05"], "9002": ["CH-09"], "9003": ["CH-02"], "9004": ["CH-04", "CH-08"],
             "9005": ["CH-06", "CH-08"], "9006": ["CH-01", "CH-03"], "9007": ["CH-12"]}
    UPDATES = [(o, {"assetnum": c[0]}) for o, c in VALID.items() if len(c) == 1]

    setUp, saved, problem = TaskCase.setUp, TaskCase.saved, TaskCase.problem
    test_grader_uses_the_same_plant = TaskCase.test_grader_uses_the_same_plant
    test_agent_image_lists_the_declared_servers = TaskCase.test_agent_image_lists_the_declared_servers
    test_scripts_are_executable = TaskCase.test_scripts_are_executable
    test_unusable_export_is_a_setup_error = TaskCase.test_unusable_export_is_a_setup_error
    test_valid_answer_passes = TaskCase.test_valid_answer_passes

    def test_each_order_on_its_own(self):
        self.assertEqual({o: self.grader.fits(self.data, o) for o in self.VALID}, {
            "9001": ["CH-02", "CH-05", "CH-11"], "9002": ["CH-02", "CH-05", "CH-09", "CH-11"], "9003": ["CH-02"],
            "9004": ["CH-04", "CH-08", "CH-10"], "9005": ["CH-06", "CH-08"], "9006": ["CH-01", "CH-03"],
            "9007": ["CH-12"]})

    def test_expected_answer(self):
        self.assertEqual(self.grader.expected(self.data), self.VALID)

    def test_plant(self):
        for r in self.data["iot"]:
            self.assertFalse(650 < r["condenser_water_flow_gpm"] < 1000)
            self.assertFalse(46 < r["chilled_water_supply_temp_f"] < 49.5)
            self.assertFalse(40 < r["power_input_kw"] < 300)
        self.assertLessEqual(max(r["timestamp"] for r in self.data["iot"]), DAY + "15:00:00")
        for o in self.data["workorder"]:
            self.assertLessEqual(len(o["description"]), 100)
            self.assertEqual("assetnum" not in o, o["wonum"] in self.VALID)

    def test_visible_normal_reading_before_the_start_changes_nothing(self):
        """Some read "straight after a normal one" as a reading that did arrive. Both readings must give one answer."""
        real = self.grader.starts
        self.grader.starts = lambda state, *rest: {t for t in real(state, *rest)
                                                   if state.get(t - self.grader.STEP) is False}
        self.assertEqual(self.grader.expected(self.data), self.VALID)

    def test_order_of_candidates_does_not_matter(self):
        self.assertIsNone(self.problem({o: c[::-1] for o, c in self.VALID.items()}, self.saved(self.UPDATES)))

    def test_wrong_answers_fail(self):
        right = self.saved(self.UPDATES)
        for change in ({"9001": ["CH-02", "CH-05"]}, {"9004": ["CH-04"]}, {"9005": ["CH-08"]}, {"9006": ["CH-01"]},
                       {"9004": ["CH-04", "CH-08", "CH-10"]}, {"9006": ["CH-01", "CH-01", "CH-03"]}, {"9002": None},
                       {"9002": "CH-09"}, {"9002": [["CH-09"]]}, {"9008": []}):
            self.assertIsInstance(self.problem({**self.VALID, **change}, right), str, change)
        for answer in (None, [], {}, "x"):
            self.assertIsInstance(self.problem(answer, right), str)

    def test_wrong_saved_state_fails(self):
        for name, updates in {
            "nothing saved": [], "one missing": self.UPDATES[1:],
            "guessed an open one": [*self.UPDATES, ("9006", {"assetnum": "CH-01"})],
            "saved twice": [*self.UPDATES, ("9001", {})],
            "swapped": [("9001", {"assetnum": "CH-09"}), ("9002", {"assetnum": "CH-05"}), *self.UPDATES[2:]],
            "changed another order": [*self.UPDATES, ("8805", {"status": "WAPPR"})],
        }.items():
            self.assertTrue(self.problem(self.VALID, self.saved(updates)), name)
        extra = {"_id": "wo:PLANT1:1001", "_rev": "1-abc", "type": "workorder", "wonum": "1001"}
        self.assertIn("created", self.problem(self.VALID, self.saved(self.UPDATES, [extra])))


class RawReadings(LinkedOrders):
    """The linked orders again, with three faults in the readings that the records explain."""
    TASK = "match-work-orders-raw"
    VALID = {**LinkedOrders.VALID, "9006": ["CH-01", "CH-03", "CH-06"]}

    def test_each_order_on_its_own(self):
        self.assertEqual({o: self.grader.fits(self.data, o) for o in self.VALID}, {
            "9001": ["CH-02", "CH-05", "CH-11"], "9002": ["CH-02", "CH-05", "CH-09", "CH-11"], "9003": ["CH-02"],
            "9004": ["CH-04", "CH-08", "CH-10"], "9005": ["CH-06", "CH-08"], "9006": ["CH-01", "CH-03", "CH-06"],
            "9007": ["CH-12"]})

    def test_every_fault_changes_the_answer(self):
        real = self.grader.trusted
        for fault in ("clock", "unit", "stuck"):
            self.grader.trusted = lambda rows: real(rows, skip=fault)
            self.assertNotEqual(self.grader.expected(self.data), self.VALID, fault)

    def test_only_one_meter_repeats_itself(self):
        longest = {}
        for sensor in ("condenser_water_flow_gpm", "chilled_water_supply_temp_f", "power_input_kw"):
            last, run = None, 0
            for r in self.data["iot"]:
                run = run + 1 if (r["asset_id"], r[sensor]) == last else 1
                last = (r["asset_id"], r[sensor])
                longest[r["asset_id"], sensor] = max(run, longest.get((r["asset_id"], sensor), 0))
        self.assertEqual([k for k, n in longest.items() if n > 5], [("CH-06", "power_input_kw")])

    def test_plant(self):
        for o in self.data["workorder"]:
            self.assertLessEqual(len(o["description"]), 100)
            self.assertEqual("assetnum" not in o, o["wonum"] in self.VALID)


class Pair(unittest.TestCase):
    def test_only_the_case_differs(self):
        a, b = TASKS["match-work-order-a"], TASKS["match-work-order-b"]
        names = lambda t: sorted(str(p.relative_to(t)) for p in t.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
        self.assertEqual(names(a), names(b))
        for name in names(a):
            one, two = (a / name).read_text(), (b / name).read_text()
            if name.endswith("generate.py"):
                one, two = (t[:t.index("CASE = {")] + t[t.index("GATEWAY = {"):] for t in (one, two))
            elif name == "task.toml":
                two = two.replace("match-work-order-b", "match-work-order-a")
            elif name == "README.md":
                continue
            self.assertEqual(one, two, name)


if __name__ == "__main__":
    unittest.main()
