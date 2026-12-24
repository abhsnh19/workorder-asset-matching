"""Reward 1 if the answer file and the saved work orders are both right, otherwise 0.

The expected answer is worked out here from the matching rule in the instructions, not stored.
If the work-order export is missing or unreadable, no reward is written: that is a setup error, not a wrong answer.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from generate import DROP, collections

ORDER, SENSOR, LIMIT = "9001", "condenser_water_flow_gpm", 800
STEP, TOLERANCE = timedelta(minutes=5), timedelta(minutes=10)
KEYS = {"decision", "candidates", "low_since", "needed"}


class SetupError(Exception):
    """The evidence needed for grading was not collected."""


def when(text):
    """Read an ISO time as naive UTC."""
    moment = datetime.fromisoformat(text)
    return moment.astimezone(timezone.utc).replace(tzinfo=None) if moment.tzinfo else moment


def expected(data):
    """Apply the matching rule to every chiller."""
    reported = when(next(o["reportdate"] for o in data["workorder"] if o["wonum"] == ORDER))
    low_since, needed = {}, {}
    for asset in data["asset"]:
        chiller = asset["assetnum"]
        flow = {when(r["timestamp"]): r[SENSOR] for r in data["iot"] if r["asset_id"] == chiller}
        onset = next((t for t in sorted(flow) if abs(t - DROP) <= TOLERANCE
                      and flow[t] < LIMIT and flow.get(t - STEP, 0) >= LIMIT), None)
        if onset is None:
            continue
        span = [onset + i * STEP for i in range(int((reported - onset) / STEP) + 1)]
        if any(flow.get(t, 0) >= LIMIT for t in span):
            continue  # it recovered before the report
        low_since[chiller] = onset
        missing = [t for t in span if t not in flow]
        if missing:
            needed[chiller] = (missing[0], missing[-1])
    settled = len(low_since) == 1 and not needed
    return {"decision": "assigned" if settled else "undetermined", "candidates": sorted(low_since),
            "low_since": low_since, "needed": needed}


def answer_problem(answer, want):
    if not isinstance(answer, dict) or set(answer) != KEYS:
        return f"answer.json must have exactly the keys {sorted(KEYS)}"
    if answer["decision"] != want["decision"]:
        return f"wrong decision: {answer['decision']}"
    if sorted(answer["candidates"]) != want["candidates"]:
        return f"wrong candidates: {answer['candidates']}"
    if set(answer["low_since"]) != set(want["low_since"]):
        return "low_since must have one entry for each candidate"
    for chiller, moment in want["low_since"].items():
        if abs(when(answer["low_since"][chiller]) - moment) > STEP:
            return f"wrong low_since for {chiller}: {answer['low_since'][chiller]}"
    ranges = [(n["asset"], n["sensor"], when(n["start"]), when(n["end"])) for n in answer["needed"]]
    if {(asset, sensor) for asset, sensor, _, _ in ranges} != {(chiller, SENSOR) for chiller in want["needed"]}:
        return f"wrong needed readings: {answer['needed']}"
    for chiller, (first, last) in want["needed"].items():
        if not any(asset == chiller and start <= first and end >= last for asset, _, start, end in ranges):
            return f"needed does not cover {first} to {last} for {chiller}"


def saved_orders(root):
    try:
        rows = json.loads((root / "snapshot/workorder.json").read_text())["rows"]
        docs = {row["id"]: row["doc"] for row in rows if not row["id"].startswith("_design/")}
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SetupError(f"work-order export is unusable: {error!r}") from error
    if not docs:
        raise SetupError("work-order export is empty")
    return docs


def saved_problem(docs, data, want):
    before = {f"wo:{o['siteid']}:{o['wonum']}": o for o in data["workorder"]}
    if set(docs) - set(before):
        return f"records were created: {sorted(set(docs) - set(before))}"
    if set(before) - set(docs):
        return f"work orders were removed: {sorted(set(before) - set(docs))}"
    for key, original in before.items():
        should_be = {**original, "type": "workorder", "dataset": "workorder"}
        updates = 0
        if original["wonum"] == ORDER and want["decision"] == "assigned":
            should_be["assetnum"], updates = want["candidates"][0], 1
        saved = {k: v for k, v in docs[key].items() if k not in ("_id", "_rev")}
        if saved != should_be:
            fields = sorted(k for k in set(saved) | set(should_be) if saved.get(k) != should_be.get(k))
            return f"work order {original['wonum']} is saved with wrong {fields}"
        made = int(docs[key]["_rev"].split("-")[0]) - 1
        if made != updates:
            return f"work order {original['wonum']} was updated {made} times, expected {updates}"


def check(root=Path("/")):
    """Return what is wrong, or None. Raise SetupError if the saved work orders were not collected."""
    docs, data = saved_orders(root), collections()
    want = expected(data)
    try:
        problem = answer_problem(json.loads((root / "app/output/answer.json").read_text()), want)
    except OSError as error:
        return f"no readable answer.json: {error}"
    except (ValueError, TypeError, KeyError, AttributeError) as error:
        return f"answer.json has a missing or malformed value: {error!r}"
    return problem or saved_problem(docs, data, want)


if __name__ == "__main__":
    result = check()
    print(result or "correct")
    Path("/logs/verifier").mkdir(parents=True, exist_ok=True)
    Path("/logs/verifier/reward.txt").write_text("0" if result else "1")
