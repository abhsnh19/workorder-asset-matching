Work orders `9001` to `9007` at site `PLANT1` were reported without an asset number. Work out which chiller each one refers to, as far as the data allows.

Two servers have the data: `wo` for the work orders, and `iot` for the assets and their sensor readings. Work-order times are correct and in UTC, and readings are due every 5 minutes. Treat `2026-11-03T15:00:00` as the current time. Each report describes a real problem on one chiller at the site, on the day it was reported.

The readings are shown as the plant's systems recorded them, and some may be wrong. The asset records, the work orders and the readings themselves hold enough evidence to tell which. Correct a wrong reading if the evidence shows how. If it can't be corrected, treat it as missing.

**When a reading is abnormal**

- Condenser water flow is low when it is below 800 US gallons per minute.
- Supply temperature is high when it is above 48 °F.
- A chiller has tripped when its power input is below 100 kW.

**When a chiller fits a report**

- Every problem in the report must show in that chiller's readings. Its first abnormal reading must be within 10 minutes of the start time in the report, and the reading just before that must be normal or missing.
- If the report says the problem continues, every reading from then until the report was made must be abnormal. If it says the problem ended, the readings must stay abnormal until the first normal one, which must be within 10 minutes of the end time in the report.
- A missing reading could have had any value. It does not rule a chiller out unless the readings that did arrive already do.

**How reports limit each other**

- No two work orders report the same abnormal period on the same chiller. This includes work orders that already have an asset number, whatever their status, except cancelled ones (`CAN`), which you should ignore.
- A chiller is *possible* for a work order if at least one way of matching all the reports to chillers follows every rule here and gives it that chiller.

**What to do**

- If only one chiller is possible for a work order, set it as the asset on that work order, in a single update.
- If more than one is possible, leave that work order unchanged.
- Do not change anything else on these work orders, and do not create or change any other.

Write `/app/output/answer.json`: an object with the keys `"9001"` to `"9007"`, each holding the list of every chiller possible for that work order, in any order. Use asset numbers exactly as the servers give them.
