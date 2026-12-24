import json
from datetime import datetime, timedelta

from mcp_client import call

SITE, ORDER, FLOW, LIMIT = "PLANT1", "9001", "condenser_water_flow_gpm", 800
STEP = timedelta(minutes=5)

report = call("wo", "get_workorder", wonum=ORDER, site_id=SITE)["work_order"]
reported = datetime.fromisoformat(report["reportdate"]).replace(tzinfo=None)
stated = reported.replace(hour=14, minute=0)  # "dropped around 14:00"
first, last = stated - timedelta(minutes=15), reported

low_since, needed = {}, []
for chiller in call("iot", "assets", site_name=SITE, assettype="CHILLER")["assets"]:
    asset = chiller["asset_id"]
    page = call("iot", "history", site_name=SITE, asset_id=asset, sensors=[FLOW],
                start=first.isoformat(), end=(last + STEP).isoformat())
    assert not page["has_more"]
    low = {datetime.fromisoformat(r["timestamp"]): r[FLOW] < LIMIT for r in page["observations"]}
    starts = [t for t in low if low[t] and low.get(t - STEP) is False and abs(t - stated) <= timedelta(minutes=10)]
    if not starts or not all(is_low for t, is_low in low.items() if t >= starts[0]):
        continue  # never dropped, or recovered before the report
    low_since[asset] = starts[0].isoformat()
    if max(low) < last:
        needed.append({"asset": asset, "sensor": FLOW, "start": max(low).isoformat(), "end": last.isoformat()})

assigned = len(low_since) == 1 and not needed
if assigned:
    call("wo", "update_workorder", wonum=ORDER, site_id=SITE, asset_num=next(iter(low_since)))
with open("/app/output/answer.json", "w") as f:
    json.dump({"decision": "assigned" if assigned else "undetermined", "candidates": list(low_since),
               "low_since": low_since, "needed": needed}, f, indent=2)
