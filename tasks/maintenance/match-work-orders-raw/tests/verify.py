"""Reward 1 if the answer file and the saved work orders are both right, otherwise 0.

The expected answer is worked out here from the rules in the instructions, not stored.
If the work-order export is missing or unreadable, no reward is written: that is a setup error, not a wrong answer.
"""
import json
from datetime import datetime, timedelta
from pathlib import Path

from generate import CHILLERS, FLOW, POWER, STEP, TEMP, at, collections, trusted

TOLERANCE = timedelta(minutes=10)
ABNORMAL = {FLOW: lambda v: v < 800, TEMP: lambda v: v > 48, POWER: lambda v: v < 100}
# What each report says: sensor, stated start, stated end (None if it continued until the report).
REPORTS = {
    "9001": [(FLOW, at(3, "14:00"), None), (TEMP, at(3, "14:20"), None)],
    "9002": [(FLOW, at(3, "14:00"), None)],
    "9003": [(FLOW, at(3, "13:50"), None)],
    "9004": [(TEMP, at(3, "09:00"), at(3, "09:30"))],
    "9005": [(TEMP, at(3, "09:10"), None)],
    "9006": [(POWER, at(2, "20:00"), at(2, "20:40"))],
    "9007": [(POWER, at(2, "19:50"), at(2, "21:10"))],
    "8802": [(FLOW, at(2, "10:00"), at(2, "11:00"))],
    "8803": [(TEMP, at(3, "09:00"), at(3, "09:30"))],
    "8805": [(TEMP, at(3, "09:10"), None)],
    "8807": [(FLOW, at(3, "14:00"), None)],
}


class SetupError(Exception):
    """The evidence needed for grading was not collected."""


def times(first, last):
    return [first + i * STEP for i in range(int((last - first) / STEP) + 1)]


def starts(state, stated_start, stated_end, reported):
    """Every start time that the readings allow. state maps a time to abnormal or not; missing times could be either."""
    allowed = set()
    for start in times(stated_start - TOLERANCE, stated_start + TOLERANCE):
        if state.get(start - STEP) is True:
            continue
        if stated_end is None:
            if all(state.get(t) is not False for t in times(start, reported)):
                allowed.add(start)
        elif any(state.get(end) is not True and all(state.get(t) is not False for t in times(start, end - STEP))
                 for end in times(stated_end - TOLERANCE, stated_end + TOLERANCE)):
            allowed.add(start)
    return allowed


def options(data):
    """For each order, the chillers that fit it on its own, with the start times allowed for each symptom."""
    states = {(c, s): {} for c in CHILLERS for s in ABNORMAL}
    for r in trusted(data["iot"]):
        for sensor, test in ABNORMAL.items():
            if sensor not in r:
                continue
            states[r["asset_id"], sensor][datetime.fromisoformat(r["timestamp"])] = test(r[sensor])
    found = {}
    for o in data["workorder"]:
        if o["wonum"] not in REPORTS or o["status"] == "CAN":
            continue
        reported = datetime.fromisoformat(o["reportdate"]).replace(tzinfo=None)
        found[o["wonum"]] = {}
        for chiller in [o["assetnum"]] if "assetnum" in o else CHILLERS:
            periods = {s: starts(states[chiller, s], a, b, reported) for s, a, b in REPORTS[o["wonum"]]}
            if all(periods.values()):
                found[o["wonum"]][chiller] = periods
    return found


def fits(data, wonum):
    return sorted(options(data)[wonum])


def clash(one, two):
    """True if two orders on the same chiller can only be describing the same abnormal period."""
    return any(len(one[s] | two[s]) == 1 for s in set(one) & set(two))


def expected(data):
    """Try every pairing of orders and chillers, and keep the chillers used by at least one consistent pairing."""
    choices = options(data)
    orders = sorted(choices, key=lambda o: len(choices[o]))
    possible = {o: set() for o in orders}

    def extend(chosen):
        if len(chosen) == len(orders):
            for o, c in chosen.items():
                possible[o].add(c)
            return
        o = orders[len(chosen)]
        for c, periods in choices[o].items():
            if not any(c == other and clash(periods, choices[p][c]) for p, other in chosen.items()):
                extend({**chosen, o: c})

    extend({})
    return {o["wonum"]: sorted(possible[o["wonum"]]) for o in data["workorder"] if "assetnum" not in o}


def answer_problem(answer, want):
    if not isinstance(answer, dict) or set(answer) != set(want):
        return f"answer.json must have exactly the keys {sorted(want)}"
    wrong = [o for o in want if not isinstance(answer[o], list) or sorted(answer[o]) != want[o]]
    if wrong:
        return f"wrong chillers for {wrong}: {[answer[o] for o in wrong]}"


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
        chillers, updates = want.get(original["wonum"], []), 0
        if len(chillers) == 1:
            should_be["assetnum"], updates = chillers[0], 1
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
    except (ValueError, TypeError) as error:
        return f"answer.json has a missing or malformed value: {error!r}"
    return problem or saved_problem(docs, data, want)


if __name__ == "__main__":
    result = check()
    print(result or "correct")
    Path("/logs/verifier").mkdir(parents=True, exist_ok=True)
    Path("/logs/verifier/reward.txt").write_text("0" if result else "1")
