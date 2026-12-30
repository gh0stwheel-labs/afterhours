# Afterhours · Promptbreeder pilot

We use [Dylan Banarse’s Promptbreeder](https://github.com/dylski/promptbreeder) under the [MIT license](LICENSE). The paired task and mutation instructions, hypermutation template and binary tournament are adapted from [mutator.py](https://github.com/dylski/promptbreeder/blob/main/mutator.py) and [ga.py](https://github.com/dylski/promptbreeder/blob/main/ga.py). See [Fernando et al.](https://arxiv.org/abs/2309.16797) for the original method.

## Population study

**Preliminary · seed 1000 only.** The [first paired run](results/population-1000.json) ended at 35/48 for RSI and 25/48 for Fixed. Across the 48 English messages both were correct on 23, only RSI on 12, only Fixed on two, and neither on 11. The primary endpoint is generation 20. We will report the paired distribution across ten seeds separately.

The [interactive chart](https://gh0stwheel-labs.github.io/afterhours/#rsi) shows final accuracy, peak accuracy and the first checkpoint at that peak for each strategy. Best-so-far is the maximum through the current checkpoint, including generation zero. It stays flat until the next observed improvement. Untested generations do not contribute. The primary endpoint remains final accuracy.

For a local snapshot of all completed pairs, run `node scripts/population_charts.cjs` from the project root with the private run summary present. Open `reports/population-accuracy.html` offline. This viewer only reads the summary and never calls the model.

The population experiment runs locally. Each generation randomly pairs ten candidates into five tournaments. The winner by training accuracy survives and proposes a child. Some proposals combine rules from both parents. Only RSI may mutate and inherit the editor. Twelve cases provide error feedback. Eight separate validation cases rank the best policy so far, with training accuracy breaking ties. Exact ties preserve the incumbent.

After selection, we score the saved policies at generations 0, 5, 10, 15 and 20. The same 48 private cases were used for previous controls, so this measures performance on a familiar benchmark. The earlier studies below used the eight validation cases for testing instead.

| Seed 1000 | Local model calls | Total tokens | Included editor rewrites (tokens) |
| --- | ---: | ---: | ---: |
| Shared initialization | 209 | 31,333 | 0 |
| Fixed | 2,300 | 350,693 | 0 |
| RSI | 2,390 | 376,578 | 13,661 |

The arms have equal call and token ceilings per paired cycle. Totals include evaluation. Shared initialization is counted once. The public data contains aggregate counts only.

## Reproduce locally

Use Python 3.12 with the standard library. From the repository root, set QWEN_SERVER and QWEN_WEIGHTS in a local .env as in [the model setup](../docs/qwen.md). Keep the existing cycle limits. The pilot reads just those paths and five integer limits. It starts a private single-slot loopback llama.cpp server on port 18439 and shuts it down after the run. No provider credentials, database or telemetry needed.

```sh
python3 -m breeder
# Use the directory printed at startup for RUN
python3 -m breeder.audit "$RUN"
python3 -m breeder.chart "$RUN/report.json" site/promptbreeder.svg
python3 -m pytest -q breeder/tests
```

## What changes

One Qwen3-4B-Instruct-2507 model chooses the next action, edits the task instruction and edits its own editing instruction. Generation is restricted to eight literal action names when routing. Only synthetic opening messages enter the routing request. Accuracy counts exact matches against expected_first_action. No generated code is executed. This measures first-action routing only.

The pilot uses a two-member parent–child tournament. The common parent is scored once. Both optimizers receive their respective current training errors, the same 12 public experience and regression examples, six proposals each and the same seed schedule. Fixed always uses the original editing instruction. RSI rewrites its inherited editing instruction in rounds 1, 3 and 5 before proposing a new task instruction. The schedule replaces random hypermutation so the small run exercises recursion. A child replaces its parent on a win or tie. A loss discards both edits. The mutation template and evaluator stay fixed. Ties are neutral moves.

All generations are frozen before scoring the eight public fixture_eval examples. None of those scores feeds selection. The shared generation-zero score is repeated as the baseline. We use the final round for comparison. One seed and eight public cases cannot establish generalization. A single correct answer shifts the score by 12.5 percentage points.

The cycle has one shared hard ceiling. Search opportunities match, actual compute differs. The 275 calls comprise 12 shared training classifications, 78 Fixed calls, 81 RSI calls including three meta edits and 104 held-out classifications. Cached input is included in reported server token totals. Generation uses temperature 0.7 with seed 100 plus round, routing uses greedy decoding with seed 42. Hardware and backend differences can affect reruns. The audit replays saved outputs and verifies selections, predictions and accounting without inference.

## Pilot 01

![Held-out first-action accuracy by generation](../site/promptbreeder.svg)

| Strategy | Initial test | Round 1 | Round 2 | Round 3 | Round 4 | Round 5 | Round 6 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline | 4/8 | 4/8 | 4/8 | 4/8 | 4/8 | 4/8 | 4/8 |
| Fixed | 4/8 | 4/8 | 4/8 | 4/8 | 4/8 | 4/8 | 4/8 |
| RSI | 4/8 | 5/8 | 5/8 | 3/8 | 3/8 | 3/8 | 3/8 |

RSI corrected purchase routing on F03 in round 1. The round 3 child tied its parent at 6/12 on selection and replaced it. It lost both ambiguity cases F02 and F08. This illustrates how selection ties can conceal regressions. The final RSI score was one case below the baseline. No sustained advantage was demonstrated.

The run took 83.65989983291365 seconds on the experiment timer including server startup. llama.cpp reported 41,460 tokens across 275 calls. The shared initial evaluation consumed 1,092 tokens, Fixed search 11,152, RSI search 16,432 including meta edits, and held-out scoring 12,784. No external inference was used.

[Report](results/pilot-01/report.json) · [Call log](results/pilot-01/calls.jsonl)

```sh
python3 -m breeder.audit breeder/results/pilot-01
```

## Series 01 · 10 paired seeds, 12 generations

[Summary and per-seed predictions](results/series-01.json) · [Mean learning curves](../site/qwen-generations.svg) · [Paired endpoints](../site/qwen-seeds.svg)

The primary endpoint was the paired difference in held-out first-action accuracy at generation 12. Both arms finished with 37 correct decisions in 80 evaluations (46.25%). The starting policy scored 4/8 (50%). RSI won 4 pairs, tied 2 and lost 4. The exact two-sided sign test on the 8 non-tied pairs gives p = 1. This does not establish equivalence. The same eight public test cases recur across seeds, so the experiment measures sensitivity to optimization randomness on these cases.

On the 12 selection cases across 10 seeds, Fixed finished at 40/120 and RSI at 54/120. RSI adopted 22 changed mutation instructions out of 60 proposals including neutral moves. Test accuracy fell relative to the preceding generation in 15 of 120 RSI transitions and 5 of 120 Fixed transitions.

| Arm | Model calls | Exact classification cache hits | Tokens including cached prompt tokens | Direct meta tokens |
| --- | ---: | ---: | ---: | ---: |
| Fixed | 1448 | 1272 | 213891 | 0 |
| RSI | 2112 | 668 | 379689 | 26084 |

The series protocol was committed as c2015d7. Base seeds run from 1000 through 10000 in steps of 1000. Each edit uses the base seed plus the generation number. Within a pair the execution order alternates across seeds. Each arm runs in its own cycle with the same limits and 12 proposals. Inference costs vary with prompt length, repeated classification requests and six additional RSI edits. Each arm reuses greedy classification outputs only within its own cycle, keyed by the entire request. Each arm freezes its full selection history before testing. The earlier six-round pilot is excluded.

Run from the project root with the same local configuration as the pilot. The first command resumes matching local logs under reports/series-01. The second checks the recorded requests, answers, selection history and totals. Local raw logs stay outside version control. The third renders the charts from the saved summary alone.

```sh
python3 -m breeder.series
python3 -m breeder.analyze reports/series-01 breeder/results/series-01.json
python3 -m breeder.plots breeder/results/series-01.json
```

## English control prompts

[Instructions](control.py) · [Verified totals](results/control-en.json)

All four system messages, including the twelve translated demonstrations for Few-shot and the output constraint, are in English. The two columns for each dataset differ only in the customer message. The English messages are manual translations. Greedy decoding uses seed 42. The eight public scenarios were already examined during development. The 48 local replication scenarios cover six labels and include 18 clarification requests. Neither sample represents live customer traffic.

| Prompt | Pilot RU /8 | Pilot EN /8 | Replication RU /48 | Replication EN /48 |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 5 | 3 | 17 | 18 |
| Expert | 5 | 5 | 40 | 41 |
| Few-shot | 7 | 7 | 38 | 41 |
| Procedural memory | 6 | 7 | 28 | 30 |

These are static controls. A separate preliminary Russian-instruction run is excluded. The original RSI series used different instructions. Private cases and translations remain local. With those files present, run python3 -m breeder.control and python3 -m breeder.control --translated once in fresh output folders, then python3 -m breeder.control_audit to verify request hashes and scores.
