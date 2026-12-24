# match-work-orders-raw

Match seven linked work orders that have no asset number to twelve chillers, using the plant's sensor history. Some readings are wrong. This is `match-work-orders` with faults in the readings.

Proposal: [AssetOpsBench #886](https://github.com/ibm-foundation/AssetOpsBench/issues/886). **This page describes the answer.**

| | |
|---|---|
| **MCP servers** | `iot`, `wo` |
| **Agent budget** | 30 minutes |
| **Resources** | 2 CPUs, 2 GB RAM |

## Difficulty

The reports limit each other, so checking them one at a time gives wrong answers. Three of them form a chain: `9003` can only be `CH-02`, which leaves `CH-05` for `9001`, which leaves `CH-09` for `9002`. Some chillers look right but their event is already covered by another work order. One covering order was cancelled, so it doesn't count. Two gaps in the readings leave three orders open, and those orders must be left alone.

Some readings are also wrong, and the records show how. The instructions say that some may be wrong, but not which.

- **Gateway `GW-3` runs an hour behind.** Orders `8808` and `8809` give confirmed stop times that show it.
- **`CH-10` reports flow in imperial gallons.** Its asset record says so.
- **`CH-06`'s power meter was stuck** on the evening of 2 November. It repeats one value exactly, as it did before order `8811`. Those readings count as missing, which gives `9006` a third possible chiller.

In a first pilot with Terminus-2 and a limit of 40 steps, Claude Opus 5.6 solved it in 3 of 3 runs and Claude Haiku 5.5 in 1 of 8. Haiku's failed runs missed the stuck meter, the slow clock or both. These are small samples.

## Reference solution

Read the records, correct the faulty readings, list the chillers whose readings fit each one, then try every way of pairing reports with chillers and keep the consistent ones. Set the asset where only one chiller remains. The solution uses MCP tools only.

## Verification

The grader applies the same rules to its own copy of the generated readings. It checks two things:

- **The answer file:** the exact list of possible chillers for all seven orders.
- **The saved work orders:** exported from the database after the agent's container stops. `9001`, `9002`, `9003` and `9007` must have the right asset after exactly one update each. Every other order must be untouched.

If the export is missing, the grader stops without a reward, so a setup fault is not counted as a wrong answer.

| Requirement | Evidence |
|---|---|
| Finds the chillers that fit | The seven lists |
| Applies the limits between reports | `9001`, `9002`, `9004` and `9005` |
| Holds back when the data can't settle it | `9004`, `9005` and `9006` unchanged |
| Makes only the permitted changes | Saved fields and revision of every work order |

## Data and sources

Twelve invented chillers, two days of readings every 5 minutes and eighteen work orders, made by [`generate.py`](environment/seed/generate.py) with a fixed seed. No real plant data. The service files are adapted from the AssetOpsBench example tasks ([PR #885](https://github.com/ibm-foundation/AssetOpsBench/pull/885), Apache-2.0).
