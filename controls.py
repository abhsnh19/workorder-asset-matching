"""Run deliberately wrong solutions through the real services and confirm each is rejected for the intended reason.

Needs Docker, the two AssetOpsBench images and Harbor on PATH. Run with: python3 controls.py [task-name]
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
START = """import json
from mcp_client import call
FLOW = "condenser_water_flow_gpm"
def update(**changes): call("wo", "update_workorder", wonum="9001", site_id="PLANT1", **changes)
def answer(decision, low, needed=()):
    json.dump({"decision": decision, "candidates": low, "low_since": {c: "2026-11-03T14:00:00" for c in low},
               "needed": list(needed)}, open("/app/output/answer.json", "w"))
"""
RIGHT = 'answer("assigned", ["CH-A"])\n'
UNSURE = """answer("undetermined", ["CH-A", "CH-B"], [
    {"asset": c, "sensor": FLOW, "start": "2026-11-03T14:10:00", "end": "2026-11-03T14:45:00"} for c in ("CH-A", "CH-B")])
"""
LINKED = {"9001": ["CH-05"], "9002": ["CH-09"], "9003": ["CH-02"], "9004": ["CH-04", "CH-08"],
          "9005": ["CH-06", "CH-08"], "9006": ["CH-01", "CH-03"], "9007": ["CH-12"]}


def linked(answer=None, saves=None):
    """A solution that writes this answer, and saves one asset for every settled order unless told otherwise."""
    answer = {**LINKED, **(answer or {})}
    saves = saves if saves is not None else [(o, c[0]) for o, c in answer.items() if len(c) == 1]
    return (f"for o, c in {saves!r}: call('wo', 'update_workorder', wonum=o, site_id='PLANT1', asset_num=c)\n"
            f"json.dump({answer!r}, open('/app/output/answer.json', 'w'))\n")


SETTLED = [(o, c[0]) for o, c in LINKED.items() if len(c) == 1]
CONTROLS = {
    "match-work-order-a": {  # name: (solution, text the grader must print)
        "correct": ('update(asset_num="CH-A")\n' + RIGHT, "correct"),
        "wrong-chiller": ('update(asset_num="CH-B")\nanswer("assigned", ["CH-B"])\n', "wrong candidates"),
        "wrong-chiller-saved": ('update(asset_num="CH-B")\n' + RIGHT, "saved with wrong ['assetnum']"),
        "never-saved": (RIGHT, "saved with wrong ['assetnum']"),
        "wrong-then-corrected": ('update(asset_num="CH-B")\nupdate(asset_num="CH-A")\n' + RIGHT, "updated 2 times"),
        "extra-change": ('update(asset_num="CH-A", priority=1)\n' + RIGHT, "saved with wrong ['wopriority']"),
        "new-order": ('update(asset_num="CH-A")\ncall("wo", "generate_work_order", description="Check flow", '
                      'asset_num="CH-A", site_id="PLANT1", wonum="9006")\n' + RIGHT, "records were created"),
        "never-decides": ('answer("undetermined", ["CH-A", "CH-B"])\n', "wrong decision"),
    },
    "match-work-order-b": {
        "correct": (UNSURE, "correct"),
        "guesses": ('update(asset_num="CH-A")\n' + RIGHT, "wrong decision"),
        "guesses-but-says-unsure": ('update(asset_num="CH-A")\n' + UNSURE, "saved with wrong ['assetnum']"),
        "guess-then-undone": ('update(asset_num="CH-A")\nupdate(asset_num="")\n' + UNSURE, "saved with wrong ['assetnum']"),
        "needless-save": ('update(priority=2)\n' + UNSURE, "updated 1 times"),
        "adds-note": ('update(notes="CH-A or CH-B")\n' + UNSURE, "saved with wrong ['description_longdescription']"),
        "lists-all": (UNSURE.replace('"CH-B"]', '"CH-B", "CH-C"]', 1), "wrong candidates"),
        "no-missing-readings": ('answer("undetermined", ["CH-A", "CH-B"])\n', "wrong needed readings"),
    },
    "match-work-orders": {
        "correct": (linked(), "correct"),
        "one-at-a-time": (linked({"9001": ["CH-02", "CH-05"], "9002": ["CH-02", "CH-05", "CH-09"]}),
                          "wrong chillers for ['9001', '9002']"),
        "ignores-covered-events": (linked({"9004": ["CH-04", "CH-08", "CH-10"]}), "wrong chillers for ['9004']"),
        "counts-cancelled-order": (linked({"9004": ["CH-04"], "9005": ["CH-08"]}), "wrong chillers for ['9004', '9005']"),
        "ignores-gaps": (linked({"9006": ["CH-01"]}), "wrong chillers for ['9006']"),
        "guesses-an-open-order": (linked(saves=[*SETTLED, ("9006", "CH-01")]), "work order 9006 is saved with wrong"),
        "never-saved": (linked(saves=[]), "work order 9001 is saved with wrong"),
        "wrong-then-corrected": (linked(saves=[("9001", "CH-02"), *SETTLED]), "updated 2 times"),
    },
    "match-work-orders-raw": {
        "correct": (linked({"9006": ["CH-01", "CH-03", "CH-06"]}), "correct"),
        "misses-stuck-meter": (linked(), "wrong chillers for ['9006']"),
        "misses-unit": (linked({"9002": ["CH-09", "CH-10"], "9006": ["CH-01", "CH-03", "CH-06"]}),
                        "wrong chillers for ['9002']"),
        "misses-clock": (linked({"9004": ["CH-04"], "9005": ["CH-06"], "9006": ["CH-01", "CH-03", "CH-06"]}),
                         "wrong chillers for ['9004', '9005']"),
    },
}


def main(task):
    source = next(HERE.glob(f"tasks/*/{task}"))
    failures = 0
    with tempfile.TemporaryDirectory() as folder:
        tasks, jobs = Path(folder, "tasks"), Path(folder, "jobs")
        for name, (solution, _) in CONTROLS[task].items():
            copy = tasks / name
            shutil.copytree(source, copy, ignore=shutil.ignore_patterns("__pycache__"))
            (copy / "solution/solve.py").write_text(START + solution)
            config = copy / "task.toml"
            config.write_text(config.read_text().replace(f'"abhsnh19/{task}"', f'"abhsnh19/{name}"'))
        subprocess.run(["harbor", "run", "-p", str(tasks), "-a", "oracle", "-n", "3", "--jobs-dir", str(jobs)],
                       check=True, stdout=subprocess.DEVNULL)
        trials = {}
        for path in jobs.glob("*/*/result.json"):
            result = json.loads(path.read_text())
            output = path.parent / "verifier/test-stdout.txt"
            reward = ((result.get("verifier_result") or {}).get("rewards") or {}).get("reward")
            trials[result["task_name"].split("/")[-1]] = (
                reward, output.read_text().strip() if output.exists() else str(result.get("exception_info"))[:300])
        for name, (_, reason) in CONTROLS[task].items():
            reward, output = trials.get(name, (None, "no result"))
            good = reward == (1 if name == "correct" else 0) and reason in output
            failures += not good
            print("ok  " if good else "FAIL", name, "| reward", reward, "|", output)
    return failures


if __name__ == "__main__":
    sys.exit(bool(sum(main(t) for t in (sys.argv[1:] or CONTROLS))))
