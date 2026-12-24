# Work-order asset matching

Four [Harbor](https://docs.harborframework.com/tasks/overview) tasks for [AssetOpsBench](https://github.com/ibm-foundation/AssetOpsBench). An operator reports a fault without naming the machine. The agent has to work out which chiller it was from the sensor history, record it on the work order, and leave the order alone when the data can't settle it.

Proposal: [AssetOpsBench #886](https://github.com/ibm-foundation/AssetOpsBench/issues/886), under review.

> **This repository contains the answers**, in the task READMEs, solutions, graders and tests. Don't give an agent access to it during a run, and please don't use it as training data.

## Tasks

| Task | What it asks | Role |
|---|---|---|
| [`match-work-orders-raw`](tasks/maintenance/match-work-orders-raw) | Match seven linked orders to twelve chillers when some readings are wrong | Main task |
| [`match-work-orders`](tasks/maintenance/match-work-orders) | The same seven orders with correct readings | Comparison |
| [`match-work-order-a`](tasks/maintenance/match-work-order-a) | Match one order, three chillers | Warm-up |
| [`match-work-order-b`](tasks/maintenance/match-work-order-b) | The same instructions as `a`, different plant data | Warm-up |

Report `a` and `b` together. Always assigning, or never assigning, passes only one of them.

## First results

December 2026, Terminus-2, passes out of runs:

| Task | Claude Haiku 5.5 | Claude Opus 5.6 |
|---|---|---|
| `match-work-orders-raw` | 1 of 8 | 3 of 3 |
| `match-work-orders` | 7 of 8 | not run |
| `match-work-order-a` | 3 of 3 | 1 of 1 |
| `match-work-order-b` | 3 of 3 | not run |

These are small samples from one company's models, so treat them as a first look. The `match-work-orders-raw` runs had a limit of 40 steps. An earlier round of eight Haiku runs on that task isn't counted: one rule in the instructions could be read two ways, and it was reworded before these runs.

## Run them

You need Docker, Python 3.12 and Harbor 0.25.0 (`pip install harbor==0.25.0`).

The tasks use two images built from AssetOpsBench. The agent image comes from [PR #881](https://github.com/ibm-foundation/AssetOpsBench/pull/881), which isn't merged yet, so this checks out the commit used for the runs above:

```sh
git clone https://github.com/ibm-foundation/AssetOpsBench.git
cd AssetOpsBench
git fetch origin pull/881/head
git checkout 9666d8c37c9116a145a5dd74e0d6d61f4a008d05
docker build -f runtime/base/Dockerfile -t assetopsbench/runtime:base .
docker build -f runtime/mcp_tool/Dockerfile -t assetopsbench/agent:mcp-tool .
cd ..
```

Then, from this repository, check a task with its reference solution, which should score 1:

```sh
harbor run -p tasks/maintenance/match-work-orders-raw -a oracle
```

To run a model, set your provider's API key and use:

```sh
harbor run -p tasks/maintenance/match-work-orders-raw -a terminus-2 -m anthropic/claude-haiku-5-5 \
  --ak max_turns=40 \
  --extra-instruction-path ../AssetOpsBench/runtime/mcp_tool/environment-note.md
```

Keep the step limit. Without one, a run that gets stuck can go on calling the model until the time limit.

## Check them

```sh
python3.12 test_tasks.py    # offline: the plant data, reference answers and graders
python3.12 controls.py      # needs Docker: runs deliberately wrong solutions and expects each to be rejected
```

## Data and license

All plants, readings and work orders are synthetic, generated with a fixed seed. No real plant data. The service files are adapted from the AssetOpsBench example tasks ([PR #885](https://github.com/ibm-foundation/AssetOpsBench/pull/885), Apache-2.0).

Licensed under [Apache-2.0](LICENSE). Contributed independently by [abhsnh19](https://github.com/abhsnh19).
