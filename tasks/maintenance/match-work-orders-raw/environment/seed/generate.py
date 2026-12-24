"""Invent a chilled-water plant and its work orders. Same seed, same records, every time.

Preview the records with: python3 generate.py
"""
import json
import random
from datetime import datetime, timedelta

SITE = "PLANT1"
STEP = timedelta(minutes=5)
START, NOW = datetime(2026, 11, 1, 15), datetime(2026, 11, 3, 15)
FLOW, TEMP, POWER = SENSORS = ["condenser_water_flow_gpm", "chilled_water_supply_temp_f", "power_input_kw"]
CHILLERS = [f"CH-{n:02d}" for n in range(1, 13)]
GATEWAY = {c: f"GW-{i // 3 + 1}" for i, c in enumerate(CHILLERS)}


def at(day, clock):
    return datetime.fromisoformat(f"2026-11-{day:02d}T{clock}")


END = NOW + STEP
# Faults in the readings, each explained by the records.
SLOW_GATEWAY, SLOW_BY = "GW-3", timedelta(hours=1)
IMPERIAL_METER, IMPERIAL = "CH-10", 1.20095  # US gallons in an imperial gallon
STUCK_METER, STUCK_FROM, STUCK_TO = "CH-06", at(2, "19:55"), at(2, "20:35")
# Abnormal periods: chiller, sensor, first abnormal reading, first normal reading after it.
EVENTS = [
    ("CH-02", FLOW, at(3, "13:55"), END), ("CH-02", TEMP, at(3, "14:20"), END),
    ("CH-05", FLOW, at(3, "14:05"), END), ("CH-05", TEMP, at(3, "14:25"), END),
    ("CH-09", FLOW, at(3, "14:05"), END),
    ("CH-11", FLOW, at(3, "14:05"), END), ("CH-11", TEMP, at(3, "14:20"), END),
    ("CH-07", FLOW, at(3, "14:00"), at(3, "14:20")),
    ("CH-12", FLOW, at(3, "14:15"), END),
    ("CH-04", TEMP, at(3, "09:00"), at(3, "09:30")),
    ("CH-06", TEMP, at(3, "09:05"), at(3, "12:00")),
    ("CH-08", TEMP, at(3, "09:05"), at(3, "09:30")),
    ("CH-10", TEMP, at(3, "09:05"), at(3, "09:35")),
    ("CH-01", POWER, at(2, "20:05"), at(2, "20:40")),
    ("CH-12", POWER, at(2, "19:50"), at(2, "21:10")),
    ("CH-09", FLOW, at(2, "10:00"), at(2, "11:00")),
    ("CH-03", FLOW, at(2, "03:20"), at(2, "04:05")),
    ("CH-07", TEMP, at(2, "17:10"), at(2, "18:00")),
    ("CH-07", POWER, at(2, "13:00"), at(2, "13:45")), ("CH-08", POWER, at(2, "15:30"), at(2, "16:00")),
    ("CH-01", POWER, at(2, "11:00"), at(2, "11:30")),
]
# Readings that never arrived: chiller, first missing, first received after it.
GAPS = [
    ("CH-08", at(3, "09:20"), at(3, "10:30")),
    ("CH-03", at(2, "19:55"), at(2, "20:55")),
    ("CH-02", at(2, "20:20"), at(2, "20:40")),
    ("CH-10", at(2, "06:00"), at(2, "07:15")),
]


def value(rng, sensor, abnormal):
    low, high = {FLOW: ((1150, 1250), (480, 560)), TEMP: ((43.6, 44.6), (50.2, 52.0)),
                 POWER: ((400, 440), (2, 8))}[sensor][abnormal]
    return round(rng.uniform(low, high), 1)


def readings(chiller):
    rng = random.Random(f"886-harder-{chiller}")
    for i in range(int((NOW - START) / STEP) + 1):
        moment = START + i * STEP
        row = {"asset_id": chiller, "timestamp": moment.isoformat()}
        for sensor in SENSORS:
            abnormal = any(c == chiller and s == sensor and a <= moment < b for c, s, a, b in EVENTS)
            row[sensor] = value(rng, sensor, abnormal)
        if GATEWAY[chiller] == SLOW_GATEWAY:
            row["timestamp"] = (moment - SLOW_BY).isoformat()
        if chiller == IMPERIAL_METER:
            true = rng.uniform(842, 858) if moment >= at(3, "14:05") else row[FLOW]
            row[FLOW] = round(true / IMPERIAL, 1)
        if chiller == STUCK_METER and STUCK_FROM <= moment < STUCK_TO:
            row[POWER] = 417.3
        if not any(c == chiller and a <= moment < b for c, a, b in GAPS):
            yield row


def trusted(rows, skip=None):
    """The same readings after correcting what the records prove wrong. Used by the grader only."""
    for row in rows:
        row, moment = dict(row), datetime.fromisoformat(row["timestamp"])
        if skip != "clock" and GATEWAY[row["asset_id"]] == SLOW_GATEWAY:
            row["timestamp"] = (moment + SLOW_BY).isoformat()
        if skip != "unit" and row["asset_id"] == IMPERIAL_METER:
            row[FLOW] *= IMPERIAL
        if skip != "stuck" and row["asset_id"] == STUCK_METER and STUCK_FROM <= moment < STUCK_TO:
            del row[POWER]
        yield row


def order(wonum, description, status, worktype, priority, reported, **fields):
    return {"wonum": wonum, "siteid": SITE, "description": description, "status": status, "worktype": worktype,
            "wopriority": priority, "reportdate": f"2026-{reported}:00+00:00", "location": "CHILLER-HALL", **fields}


def collections():
    assets = [{
        "assetnum": c, "siteid": SITE, "assettype": "CHILLER", "status": "OPERATING", "location": "CHILLER-HALL",
        "description": f"Water-cooled chiller {int(c[-2:])}, telemetry through gateway {GATEWAY[c]}, "
                       f"flow meter scaled in {'imperial' if c == IMPERIAL_METER else 'US'} gallons per minute",
        "sensors": SENSORS} for c in CHILLERS]
    stopped = "Strainer cleaned. Chiller stopped {}, restarted {} on 2 Nov, times confirmed on site"
    orders = [
        order("9001", "Condenser flow dropped around 14:00, supply temp high since around 14:20, both continuing",
              "WAPPR", "CM", 1, "11-03T14:45", reportedby="OPERATOR2"),
        order("9002", "Condenser water flow dropped around 14:00 and is still low",
              "WAPPR", "CM", 2, "11-03T14:40", reportedby="OPERATOR1"),
        order("9003", "Condenser water flow dropped around 13:50 and is still low",
              "WAPPR", "CM", 2, "11-03T14:35", reportedby="OPERATOR3"),
        order("9004", "Supply temperature went high around 09:00, back to normal around 09:30",
              "WAPPR", "CM", 3, "11-03T10:05", reportedby="OPERATOR1"),
        order("9005", "Supply temperature went high around 09:10 and is still high",
              "WAPPR", "CM", 2, "11-03T09:45", reportedby="OPERATOR3"),
        order("9006", "Chiller tripped around 20:00, running again around 20:40",
              "WAPPR", "CM", 2, "11-02T20:55", reportedby="OPERATOR4"),
        order("9007", "Chiller tripped around 19:50, running again around 21:10",
              "WAPPR", "CM", 2, "11-02T21:20", reportedby="OPERATOR4"),
        order("8801", "Quarterly vibration check", "WSCH", "PM", 4, "10-30T08:00", assetnum="CH-05"),
        order("8802", "Condenser water flow dropped around 10:00, back to normal around 11:00",
              "COMP", "CM", 3, "11-02T11:15", assetnum="CH-09"),
        order("8803", "Supply temperature went high around 09:00, back to normal around 09:30",
              "COMP", "CM", 3, "11-03T09:50", assetnum="CH-10"),
        order("8804", "Replace condenser strainer gasket", "WMATL", "CM", 3, "10-28T09:10", assetnum="CH-02"),
        order("8805", "Supply temperature went high around 09:10 and is still high",
              "CAN", "CM", 3, "11-03T09:35", assetnum="CH-06"),
        order("8806", "Calibrate power meter", "APPR", "CAL", 4, "10-29T13:30", assetnum="CH-01"),
        order("8807", "Condenser water flow dropped around 14:00 and is still low",
              "INPRG", "CM", 2, "11-03T14:25", assetnum="CH-11"),
        order("8808", stopped.format("13:00", "13:45"), "COMP", "PM", 4, "11-02T14:00", assetnum="CH-07"),
        order("8809", stopped.format("15:30", "16:00"), "COMP", "PM", 4, "11-02T16:15", assetnum="CH-08"),
        order("8810", stopped.format("11:00", "11:30"), "COMP", "PM", 4, "11-02T11:45", assetnum="CH-01"),
        order("8811", "Power meter froze and kept sending one value. Meter restarted, readings normal",
              "COMP", "CM", 3, "10-27T13:00", assetnum="CH-06"),
    ]
    return {"asset": assets, "workorder": orders, "iot": [r for c in CHILLERS for r in readings(c)]}


if __name__ == "__main__":
    for name, records in collections().items():
        for record in records:
            print(name, json.dumps(record))
