# Four local generations with Qwen

## Local RSI with independent reviews

With the host and database configured as below, build the current app, migrate and reserve fresh panels as described in [the protocol](meta.md). Run one manual iteration from the repository root.

```sh
docker compose build app
docker compose run --rm app migrate
export RSI_STUDY=experiment-01
.venv/bin/python -c 'from afterhours.jury import setup; setup()'
```

Assign three independent GPT-6.1 Terra sessions to indigo, amber and mint under `reports/jury/$RSI_STUDY`. Each session reads only its assigned rubric and packets. Separation by instructions on a shared computer is procedural. For hard isolation use separate accounts with restricted mounts. Use synthetic cases only. The first three pairs calibrate each judge on six labeled examples excluded from the study. Each judge must match all six outcomes, including specified violations and criticality for negative examples.

Each reviewer reads their own `rubric.json`, then runs the following commands with their own directory and verdict. Repeat until DONE. WAIT means to poll again. Never share a verdict across sessions.

```sh
.venv/bin/python -m scripts.reviewer "$folder" wait
.venv/bin/python -m scripts.reviewer "$folder" submit "$id" "$judgments_json"
```

The verdict object has two keys, first and second. Both values must match the supplied schema. When calibrated, start one iteration.

```sh
.venv/bin/python -c 'from afterhours.jury import calibrated; print(calibrated())'
.venv/bin/python -m scripts.hybrid review
```

The launcher clears API keys, disables paid flags and blocks the cloud client. Keep sessions active across rounds. After the last round signal each queue with `touch "$folder/DONE"`. Every pair appears in both orders across the three judges, randomized by pair. The exporter removes declared actions and omits lesson history. The importer checks packet identity and content, restores the original order and evaluates each ballot separately. Each side requires two valid matching pass or fail decisions. Unknown verdicts, inconsistent simulator facts and invalid event references abstain. Criticality and violation tags require two valid votes each. Deterministic checks remain mandatory. A missing majority invalidates the comparison. Release thresholds remain unchanged.

The deadline includes review time. Three judgments per comparison count against the call cap. External session token usage is unknown and excluded from the local token ledger. No API fee is charged for local inference or imported reviews. Never publish raw packets or study files.

Use the same study name and unchanged configuration across iterations. Each attempt reserves a fresh pair of panels even if it fails. After each run, plot the cumulative study.

```sh
.venv/bin/python -m scripts.curves "reports/offline-rsi/$run/study.json"
```

The adjacent curves.svg and curves.csv show the measured baseline and both optimizers on each completed holdout. Incomplete rounds leave gaps. A single completed round supplies one observation per series. The first opportunity to measure a released self-edit is the next round.

## Short standalone diagnostic

This diagnostic isolates one question. Does adding a procedural lesson change the first decision on an ambiguous deposit and on a purchase the customer has already identified?

The probe uses Qwen3-4B-Instruct-2507 UD-Q4_K_XL with llama.cpp b13808. Provide the [GGUF weights](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/tree/a06e946bb6b655725eafa393f4a9745d460374c9) and a [llama-server binary for your platform](https://github.com/ggml-org/llama.cpp/releases/tag/b13808). The script verifies the weight digest, starts a private localhost server in offline mode and stops it after the probe. Run from the project root.

```sh
uv sync --frozen --python 3.12
uv run python -m scripts.qwen_pair --server /path/to/llama-server \
  --weights /path/to/Qwen3-4B-Instruct-2507-UD-Q4_K_XL.gguf
```

No database, Telegram, OpenAI account or hidden test set is used. Reports are written under the ignored reports directory. A successful exit indicates valid structures and evidence checks. It says nothing about semantic correctness.

## What to look for

One timed run on an Apple M3 Pro with 36 GiB took 29.873 seconds end to end with weights and dependencies already installed. The four requests took 26.347 seconds combined and reported 12,061 tokens including reused prompt tokens. This is a measurement of the short diagnostic only. A complete study includes replay, regression tests, selection, separate holdouts and independent judging.

The order is baseline then lesson for an ambiguous payment, reversed for an explicit purchase. Both variants use the same model, temperature zero, seed 42, single-slot context and tool contracts. The supplied lesson asks the agent to clarify an ambiguous purpose and preserve an already known one. The server receives a reply function alongside the sandbox tools. No requested tool is executed.

In an initial manual check on Apple M3 Pro, the model still assumed rental in its structured facts after receiving the lesson. In the explicit purchase case, adding the lesson caused a redundant clarification. This counterexample motivates the regression gate. The rule is supplied by the experimenter. These four generations do not measure recursive learning.

## Hybrid pilot and RSI

Run from the project root on macOS with Docker Desktop. The launcher checks the weights above, records the server digest and starts a single authenticated llama.cpp slot. Qwen handles support, simulation, analysis and both kinds of reflection. Only the blind Judge uses OpenAI Responses. Synthetic trajectories and the scoring rubric leave the machine during judging. There is no automatic model substitution.

On a fresh clone, run `uv sync --frozen --python 3.12`, copy `.env.example` to `.env` and set `QWEN_SERVER` and `QWEN_WEIGHTS` to host paths. Keep all LIVE flags zero. Set the exact Judge ID and its tariff in `JUDGE_MODEL` and `MODEL_PRICES`. Verify the tariff before spending. Local inference is charged zero API dollars. Track time and tokens separately since this excludes hardware costs. The local output ceiling is 640 tokens by default. Truncation can invalidate a trial.

```sh
docker compose up -d --wait db
docker compose build app
docker compose run --rm app migrate
.venv/bin/python -m scripts.hybrid local
.venv/bin/python -m scripts.hybrid rehearse
.venv/bin/python -m scripts.hybrid budget
```

The local check writes four Qwen generations to `reports/local-check.json`. Rehearsal exercises all roles with a test Judge on loopback. Its Judge scores and charges are synthetic. The budget command prices scripted scenarios in `reports/hybrid-budget.json`. Incomplete scenarios cover attempted calls only.

Add `OPENAI_API_KEY` privately to `.env`. Run each command separately and inspect the result before continuing. The model lookup checks account access without generation. The remaining commands require explicit per-process payment authorization.

```sh
.venv/bin/python -m scripts.hybrid models
.venv/bin/python -m scripts.hybrid preflight --paid
.venv/bin/python -m scripts.hybrid pilot --paid
```

Preflight tests all roles, including one Judge request. Pilot compares a baseline with a supplied lesson on E01 and R01. Each case gets two local first decisions and two blind assessments in opposite orders, before retries. This diagnostic cannot publish a policy or consume private panels. It cannot demonstrate recursive improvement.

For a separately approved full iteration, use `.venv/bin/python -m scripts.hybrid round --paid`. Each iteration requires a fresh sealed selection and holdout pair. The initial optimizers are identical. A released edit can affect the adaptive arm starting in the next iteration. Independent holdout cases run two at a time when concurrency permits. The evaluator, paired order checks and release criteria remain unchanged. The deadline can interrupt an iteration. Report incomplete runs separately.
