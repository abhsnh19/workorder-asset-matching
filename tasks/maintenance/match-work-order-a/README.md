# match-work-order-a

Match a work order that has no asset number to a chiller, using the plant's sensor history. This is one of a pair of tasks with identical instructions; report their results together.

Proposal: [AssetOpsBench #886](https://github.com/ibm-foundation/AssetOpsBench/issues/886). **This page describes the answer.**

| | |
|---|---|
| **MCP servers** | `iot`, `wo` |
| **Agent budget** | 15 minutes |
| **Resources** | 2 CPUs, 2 GB RAM |

## Difficulty

A planner has to decide which machine an operator meant before sending a crew. Two chillers lose condenser water flow at the reported time, but only one stays low until the report. The third has a gap in its readings, hours before the event, which does not affect the match. In a first pilot with Terminus-2, Claude Haiku 5.5 solved it in 3 of 3 runs and Claude Opus 5.6 in 1 of 1, so it is easy for current models.

## Reference solution

Read the order, get each chiller's flow around the reported time, and apply the matching rule. Set the asset only if one chiller is left and none of its readings are missing. The solution uses MCP tools only.

## Verification

The grader applies the matching rule to its own copy of the generated readings. It checks two things:

- **The answer file:** decision, candidates, start of the low flow (within one reading) and any readings still needed.
- **The saved work orders:** exported from the database after the agent's container stops. Only the asset number on `9001` may differ, after exactly one update. Every other order must be untouched.

If the export is missing, the grader stops without a reward, so a setup fault is not counted as a wrong answer.

| Requirement | Evidence |
|---|---|
| Finds the right chiller | `candidates` and `low_since` |
| Judges whether the evidence is enough | `decision` and `needed` |
| Makes only the permitted change | Saved fields and revision of every work order |

## Data and sources

Three invented chillers, two days of readings every 5 minutes and five work orders, made by [`generate.py`](environment/seed/generate.py) with a fixed seed. No real plant data. The service files are adapted from the AssetOpsBench example tasks ([PR #885](https://github.com/ibm-foundation/AssetOpsBench/pull/885), Apache-2.0).
