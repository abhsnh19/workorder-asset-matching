"""Invent a small chilled-water plant and its work orders. Same seed, same records, every time.

Preview the records with: python3 generate.py
"""
import json
import random
from datetime import datetime, timedelta

SITE = "PLANT1"
STEP = timedelta(minutes=5)
START, NOW = datetime(2026, 11, 1, 15), datetime(2026, 11, 3, 15)
DROP = datetime(2026, 11, 3, 14)


def at(hour, minute=0):
    return datetime(2026, 11, 3, hour, minute)


# The only part that differs between the paired tasks.
# low: flow is low from the first time up to, not including, the second. missing: no readings in that range.
CASE = {
    "CH-A": {"low": (DROP, NOW + STEP), "missing": (at(14, 15), NOW + STEP)},
    "CH-B": {"low": (DROP, at(14, 20)), "missing": (at(14, 15), NOW + STEP)},
    "CH-C": {"low": None, "missing": None},
}
GATEWAY = {"CH-A": "GW-1", "CH-B": "GW-1", "CH-C": "GW-2"}
SENSORS = ["condenser_water_flow_gpm", "chilled_water_supply_temp_f", "power_input_kw"]


def inside(moment, span):
    return span is not None and span[0] <= moment < span[1]


def readings(chiller, case):
    rng = random.Random(f"886-{chiller}")
    rows, warmth = [], 0.0
    for i in range(int((NOW - START) / STEP) + 1):
        moment = START + i * STEP
        low = inside(moment, case["low"])
        warmth = min(warmth + 0.5, 5.0) if low else max(warmth - 0.5, 0.0)
        row = {
            "asset_id": chiller, "timestamp": moment.isoformat(),
            "condenser_water_flow_gpm": round(rng.uniform(480, 560) if low else rng.uniform(1150, 1250), 1),
            "chilled_water_supply_temp_f": round(44 + warmth + rng.uniform(-0.3, 0.3), 1),
            "power_input_kw": round(rng.uniform(400, 420) + 6 * warmth, 1)}
        if not inside(moment, case["missing"]):
            rows.append(row)
    return rows


def order(wonum, description, status, worktype, priority, reported, **fields):
    return {"wonum": wonum, "siteid": SITE, "description": description, "status": status, "worktype": worktype,
            "wopriority": priority, "reportdate": f"{reported}+00:00", "location": "CHILLER-HALL", **fields}


def collections():
    assets = [{
        "assetnum": chiller, "siteid": SITE, "assettype": "CHILLER", "status": "OPERATING",
        "description": f"Water-cooled chiller {chiller[-1]}, telemetry through gateway {GATEWAY[chiller]}",
        "location": "CHILLER-HALL", "sensors": SENSORS} for chiller in CASE]
    orders = [
        order("9001", "Condenser water flow dropped around 14:00 and is still low", "WAPPR", "CM", 2,
              "2026-11-03T14:45:00", reportedby="OPERATOR2"),
        order("9002", "Replace condenser strainer gasket", "WMATL", "CM", 3,
              "2026-10-28T09:10:00", reportedby="PLANNER1", assetnum="CH-B"),
        order("9003", "Quarterly vibration check", "WSCH", "PM", 4,
              "2026-10-30T08:00:00", reportedby="PLANNER1", assetnum="CH-C"),
        order("9004", "Calibrate power meter", "APPR", "CAL", 4,
              "2026-10-29T13:30:00", reportedby="PLANNER1", assetnum="CH-A"),
        order("9005", "Repair leaking hose bib by the east door", "WAPPR", "GEN", 5,
              "2026-11-02T16:20:00", reportedby="OPERATOR1"),
    ]
    return {"asset": assets, "workorder": orders, "iot": [r for c, case in CASE.items() for r in readings(c, case)]}


if __name__ == "__main__":
    for name, records in collections().items():
        for record in records:
            print(name, json.dumps(record))
