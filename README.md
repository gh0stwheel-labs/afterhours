# Afterhours · Self-Improving Customer Support Agent

**[Open the interactive demo](https://gh0stwheel-labs.github.io/afterhours/)** · [Русская версия](https://gh0stwheel-labs.github.io/afterhours/ru.html) · [Compare optimizers](https://gh0stwheel-labs.github.io/afterhours/#benchmark-0) · [Run locally](#reproduce-the-scripted-experiment)

A Russian-language support agent that can edit its procedural memory and the strategy it uses to propose those edits. Python, LangGraph, PostgreSQL and a versioned, reversible release process.

## Local Qwen · Promptbreeder

[Experiment and reproduction guide](breeder/README.md) · [Measured learning curves](site/promptbreeder.svg)

**10 paired seeds × 12 generations** · Both optimizers finished at 46.25% against a 50% baseline. RSI won four pairs and lost four, with two ties. [Learning curves](site/qwen-generations.svg) · [Per-seed comparison](site/qwen-seeds.svg) · [Data](breeder/results/series-01.json)

**Initial pilot** · Six rounds of first-action routing on Qwen3 4B. RSI reached 5/8 on held-out scenarios in rounds 1 and 2, finishing at 3/8 against 4/8 for both controls. One pilot, eight public test cases, no sustained advantage. The offline experiment runs independently of the full support stack below.

## Original support workflow

**Research status** · The recursive loop runs end to end with scripted model outputs. Local Qwen inference has been exercised on two public examples. The independent Qwen + GPT comparison is pending. No live RSI advantage is claimed.

| What to explore | Entry point |
| --- | --- |
| Review the two scripted outcomes immediately | [Results](docs/meta-results.md) or open [the interactive demo](docs/meta-demo.html) locally |
| Run four real local generations without an API key | [Qwen paired probe](docs/qwen.md) |
| Test local Qwen with a separate GPT Judge | [Hybrid pilot and RSI](docs/qwen.md#hybrid-pilot-and-rsi) |
| Follow one self-edit through validation | [Improver](afterhours/improver.py) → [paired benchmark](afterhours/meta_benchmark.py) → [version activation](afterhours/meta.py) |
| Inspect the immutable decision criteria | [Evaluator](afterhours/evaluation.py) and [tests](tests/test_meta.py) |

> Can an agent learn procedures from its interactions without weight updates or ratings? At the same budget, does improving the procedure that proposes those changes help on new tasks?

![Scripted repair scenario showing the first possible effect of an optimizer change in round two](docs/fixture-preview.png)

*Scripted control experiment. The first round selects a change. Only later rounds measure its effect.*

A customer asks about a deposit. Does the agent assume a rental, ask what the deposit is for, or follow the purchase procedure the customer already named? Afterhours identifies the first unsupported decision, proposes one rule, restores the conversation at that decision and tests the change against the current agent. Every proposed release has an evidence trail and a rollback target.

**Независимая демоверсия · Только вымышленные данные**

The business setting draws on public ARBI Exchange material. All channels, draft actions, operator tickets and evaluation tasks are simulations. No payment integration, real handoff or real customer information is required. Use fictional messages only.

[RSI demo in Russian](docs/meta-demo.html) · [RSI protocol](docs/meta.md) · [RSI results and costs](docs/meta-results.md) · [Design and sources](docs/design.md) · [Support protocol](docs/research.md) · [Local verification](docs/results.md) · [Operator guide](docs/operator.md)

Open `docs/meta-demo.html` locally to switch between two recorded Fixture comparisons. No server or credentials are needed.

## Reproduce the scripted experiment

Use Docker Desktop or Docker Engine with Compose v2. The first build downloads dependencies and tokenizer data. All fixture runs after the build use local resources only. On a fresh clone create a private environment file once.

```sh
test -f .env || cp .env.example .env
chmod 600 .env
docker compose up -d --wait db
docker compose build app worker bot
docker compose run --rm app migrate
docker compose run --rm app meta-run --scenario neutral --rounds 3
docker compose run --rm app meta-run --scenario repair --rounds 3
docker compose run --rm app meta-budget --rounds 3
docker compose run --rm app demo --mode fixture
docker compose run --rm app test
docker compose run --rm app status
```

The first two commands after migration compare a permanently fixed Improver with a version allowed to edit its own strategy. The neutral control should tie. The repair script deliberately starts with an overbroad rule. Look at `rounds[0].steps.mutation` and compare its version with the next round's incumbent. An accepted optimizer first contributes to the comparison in the **next** round. The budget command runs only local projections.

For the separate Support demo, inspect the two outcomes below.

1. Read the first JSON summary. The useful lesson prevents an unwarranted assumption. The public scripted comparison is 5/8 → 7/8. Both agents fail the same eighth scenario.
2. Read the second summary. The instruction to always ask about the transaction produces a redundant question. The regression blocks release before the evaluation panel.
3. Open the two printed files in `reports/`. Start at `report`, then inspect `proposal`, the replay trials and the first regression pair. Each trial links to its source events, checkpoints, tool outcomes and measured usage. The CLI and Telegram render the same evidence.

These are programmed model responses processed by the actual graph, database, evaluator and release rule. They demonstrate system behavior. The empirical question remains open until independent live comparisons are available.

## Running the system

```sh
docker compose run --rm app budget
docker compose run --rm app inspect --experiment EXPERIMENT_ID
docker compose run --rm app rollback --scope SCOPE_ID --version BASELINE_ID
```

Use the IDs printed by the demo. Rollback moves the pointer to an ancestor and appends an audit event. It changes that sandbox, so inspect the report first. Sessions retain their starting snapshot. A new chat picks up the current pointer.

For Telegram, add `TELEGRAM_TOKEN` and an independently generated, private `OWNER_SECRET` to `.env`. Start the two processes after migration and the fixture demo.

```sh
docker compose up -d bot worker
docker compose logs --tail=30 worker
```

| Command | Behavior |
| --- | --- |
| /start, /chat | Safety notice, private menu, new conversation |
| /demo | Saved synthetic walkthrough and harmful alternative |
| /recorded | Read-only playback of an explicitly exported live experiment, when available |
| /inspect | Latest own chat turn, tool names, facts and sources. Real task success stays unknown without a reference |
| /dream | Budget preview and a separate confirmation for one synthetic experiment |
| /report, /compare | Decision, totals, invalidation reason and versions |
| /memory, /versions | Current lessons and version graph for this scope |
| /reset | Cancel further work, close sessions and detach the current scopes |

No Telegram account is needed for local tests. Fixture replies cover the supplied stories. Unscripted questions can lead to a mock escalation. The live agent can answer free text subject to redaction and spending controls.

## Architecture

```mermaid
flowchart LR
  CLI --> App[Python application]
  Telegram --> App
  App --> Graph[LangGraph turn]
  App --> PG[(PostgreSQL)]
  PG --> Worker
  Worker --> Graph
  Worker --> Analyze --> Reflect --> Replay --> Regression --> Fresh --> Gate
  CLI --> Benchmark[Meta-Benchmark]
  Benchmark --> Improver
  Improver -->|Support lesson| Replay
  Improver -->|Self edit| Challenger[Versioned strategy]
  Challenger --> Benchmark
  Benchmark --> Holdout[Fixed vs pre-round incumbent]
  Holdout --> PG
  Gate --> PG
  Graph --> PG
  Graph --> Tools[Sandbox tools]
  Graph --> Meter[Metered model adapter]
  Worker --> Meter
  Meter --> Fixture
  Meter --> Live[OpenAI Responses or compatible chat]
  Live -. metadata .-> Langfuse
```

One package, an async bot, a worker, a CLI and PostgreSQL 16. LangGraph and the application ledger use separate database connections. The worker takes advisory locks and resumes unfinished work. No broker, periodic paid scheduler, retrieval service or model training is required. The verified Markdown cards and the full ordered list of active lessons fit in each support request.

## Development

The lockfile pins the resolved environment. The container runs Python 3.12. The test suite creates and drops a uniquely named schema on the local PostgreSQL instance. It uses scripted data and loopback HTTP servers. It never needs real API keys. For local Python tooling run the following in this directory.

```sh
uv sync --frozen --python 3.12
uv run ruff check afterhours tests
uv run ruff format --check afterhours tests
uv run mypy afterhours
```

Only Compose loads `.env` automatically. Native invocations require exported variables and a reachable test PostgreSQL. The Compose database has no published port. Use the [operator guide](docs/operator.md) for account checks, limits, private data, live mode and VPS deployment.
