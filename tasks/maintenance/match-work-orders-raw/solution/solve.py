import json
from datetime import datetime, timedelta
from itertools import product

from mcp_client import call

SITE, STEP, NEAR = "PLANT1", timedelta(minutes=5), timedelta(minutes=10)
FLOW, TEMP, POWER = "condenser_water_flow_gpm", "chilled_water_supply_temp_f", "power_input_kw"
BAD = {FLOW: lambda v: v < 800, TEMP: lambda v: v > 48, POWER: lambda v: v < 100}
# Read from the descriptions: sensor, stated start, stated end. The day is the day of the report.
SAID = {
    "9001": [(FLOW, "14:00", None), (TEMP, "14:20", None)], "9002": [(FLOW, "14:00", None)],
    "9003": [(FLOW, "13:50", None)], "9004": [(TEMP, "09:00", "09:30")], "9005": [(TEMP, "09:10", None)],
    "9006": [(POWER, "20:00", "20:40")], "9007": [(POWER, "19:50", "21:10")],
    "8802": [(FLOW, "10:00", "11:00")], "8803": [(TEMP, "09:00", "09:30")], "8807": [(FLOW, "14:00", None)],
}


# Faults the records show. Completed orders 8808 and 8809 give stop times one hour after the readings of CH-07 and CH-08,
# and all of gateway GW-3 ends at 14:00. The record of CH-10 says imperial gallons. The power reading of CH-06 repeats
# one value exactly from 19:55 to 20:30 on 2 November, as it did before order 8811, so those values count as missing.
def corrected(asset, gateway_slow, imperial, rows):
    for r in rows:
        moment = datetime.fromisoformat(r["timestamp"]) + timedelta(hours=1 if gateway_slow else 0)
        r = dict(r)
        if imperial:
            r[FLOW] *= 1.20095
        if asset == "CH-06" and r[POWER] == 417.3 and datetime(2026, 11, 2, 19, 55) <= moment <= datetime(2026, 11, 2, 20, 30):
            r[POWER] = None
        yield moment, r


def history(asset, description):
    rows, start = {}, "2026-11-02T00:00:00"
    for end in ("2026-11-03T00:00:00", "2026-11-03T15:05:00"):
        page = call("iot", "history", site_name=SITE, asset_id=asset, start=start, end=end)
        assert not page["has_more"]
        rows.update(corrected(asset, "GW-3" in description, "imperial" in description, page["observations"]))
        start = end
    return rows


def span(a, b):
    while a <= b:
        yield a
        a += STEP


def fits(rows, sensor, start, end, reported):
    """Could the readings show this problem? Missing readings are None and never rule anything out."""
    bad = lambda t: BAD[sensor](rows[t][sensor]) if t in rows and rows[t][sensor] is not None else None
    for first in span(start - NEAR, start + NEAR):
        for stop in span(end - NEAR, end + NEAR) if end else [reported + STEP]:
            if (bad(first - STEP) is not True and all(bad(t) is not False for t in span(first, stop - STEP))
                    and (end is None or bad(stop) is not True)):
                return True
    return False


data = {a["asset_id"]: history(a["asset_id"], a["description"]) for a in call("iot", "assets", site_name=SITE, assettype="CHILLER")["assets"]}
possible, stated = {}, {}
for wonum, problems in SAID.items():
    record = call("wo", "get_workorder", wonum=wonum, site_id=SITE)["work_order"]
    reported = datetime.fromisoformat(record["reportdate"]).replace(tzinfo=None)
    clock = lambda text: text and datetime.combine(reported.date(), datetime.strptime(text, "%H:%M").time())
    stated[wonum] = {s: clock(a) for s, a, _ in problems}
    possible[wonum] = [c for c in ([record["assetnum"]] if record["assetnum"] else data)
                       if all(fits(data[c], s, clock(a), clock(b), reported) for s, a, b in problems)]


def same_period(one, two):
    """On one chiller, reports of the same sensor with nearby start times are about the same period."""
    return any(abs(stated[one][s] - stated[two][s]) <= 2 * NEAR for s in set(stated[one]) & set(stated[two]))


orders, answer = list(possible), {w: set() for w in possible if w.startswith("9")}
for match in product(*possible.values()):
    if not any(match[i] == match[j] and same_period(orders[i], orders[j])
               for i in range(len(orders)) for j in range(i)):
        for wonum, chiller in zip(orders, match):
            if wonum in answer:
                answer[wonum].add(chiller)

for wonum, chillers in answer.items():
    if len(chillers) == 1:
        call("wo", "update_workorder", wonum=wonum, site_id=SITE, asset_num=next(iter(chillers)))
with open("/app/output/answer.json", "w") as f:
    json.dump({w: sorted(c) for w, c in answer.items()}, f, indent=2)
