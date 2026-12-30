# Afterhours

**Can a local support agent improve the instructions it uses to improve itself?**

[Interactive demo](https://gh0stwheel-labs.github.io/afterhours/) · [Демо на русском](https://gh0stwheel-labs.github.io/afterhours/ru.html) · [Experiment guide](breeder/README.md) · [Architecture](docs/support.md#architecture)

A customer asks how to pay a deposit. Should the agent ask what the payment is for, continue a rental, or help with a purchase? Afterhours uses this routing problem to study prompt evolution with **Qwen3 4B running locally through llama.cpp**. The model weights stay frozen.

## Preliminary result · first paired seed

**RSI chose the correct first action on 35 of 48 requests (72.92%). Fixed got 25 right (52.08%).** The difference was 10 decisions, or **+20.83 percentage points**, calculated from the counts. This is seed 1000, the first of 10 planned pairs. The result may change across seeds.

Both strategies start with the same ten candidate prompts. Fixed evolves the task prompt. Recursive self-improvement (RSI) also evolves the instruction that edits it. At generation zero, both use the best candidate from the initial population.

| Generation | 0 | 5 | 10 | 15 | 20 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed · correct out of 48 | 24 | 25 | 25 | 25 | **25** |
| RSI · correct out of 48 | 24 | 20 | 20 | 20 | **35** |

RSI trailed at all three intermediate checkpoints. At the final checkpoint it solved 12 cases that Fixed missed and missed two that Fixed solved. We scored all checkpoints after selection on the same 48 English requests used for the static controls below.

**Final Accuracy** is the score at generation 20. **Peak Accuracy** is the highest score observed at the five checkpoints. Both strategies finished at their peak in this run. Fixed first reached its peak at generation 5 and RSI at generation 20. Switch to **Best-so-far** in the demo to see the running maximum. These retrospective scores never guide selection.

[Explore the five checkpoints](https://gh0stwheel-labs.github.io/afterhours/#rsi) · [Protocol and costs](breeder/README.md#population-study) · [Seed 1000 data](breeder/results/population-1000.json)

## How much does a fixed prompt help?

On 48 synthetic requests in English, the baseline chose the correct first action **18 times**. A hand-written instruction and a prompt with 12 labeled examples each got **41 right**. All system prompts were in English. The two columns below use paired translations of the same requests.

| Fixed prompt | English requests | Russian requests |
| --- | ---: | ---: |
| Baseline · task and eight labels | 18/48 · 37.50% | 17/48 · 35.42% |
| Expert Prompt · hand-written routing guidance | **41/48 · 85.42%** | **40/48 · 83.33%** |
| Few-shot · 12 labeled examples | **41/48 · 85.42%** | 38/48 · 79.17% |
| Procedural Memory · ordered rules | 30/48 · 62.50% | 28/48 · 58.33% |

The score is exact agreement with the expected first action. Six of eight labels occur in this set. These controls measure routing accuracy, leaving full conversation resolution untested. The [demo replay](https://gh0stwheel-labs.github.io/afterhours/#replay) uses eight separate public cases. Few-shot scored 7/8 in each language there.

[Read the instructions](breeder/control.py) · [Inspect control scores](breeder/results/control-en.json)

## How prompt evolution works

Afterhours adapts [Promptbreeder](https://arxiv.org/abs/2309.16797). Each candidate inherits two pieces of text. The **task prompt** tells Qwen which support action to take. The **editor prompt** tells the same model how to rewrite the task prompt after a mistake.

In the earlier 12-generation study, one parent competes with one child per generation. Fitness is the number of correct first actions on 12 labeled training cases.

```mermaid
flowchart TD
    A["Parent · task + editor"] --> B["Collect errors · message, prediction, expected action"]
    B -->|Fixed| C["Reuse the editor"]
    B -->|RSI| D["On odd rounds, rewrite the inherited editor"]
    C --> E["Use the editor to rewrite the task prompt"]
    D --> E
    E --> F["Score the child on the same 12 cases"]
    F -->|Win or tie| G["Inherit the child's task and editor"]
    F -->|Loss| H["Keep the parent pair"]
    G --> A
    H --> A
```

**Where recursion happens.** If an edited pair survives, its new editor guides the next mutation. In a later round, Qwen can rewrite that editor again. The scoring code, labels, mutation schedule and model weights stay fixed. Only after selection ends do we evaluate the saved generations on eight held-out cases.

In the [six-generation pilot](breeder/results/pilot-01/report.json), the first mutation changed the answer on a villa purchase from `ask_amount` to the correct `continue_purchase`. A later child tied its parent at 6/12 on training data but lost two held-out cases. That regression explains why we report both scores.

[Mutation and selection code](breeder/evolution.py) · [Paired experiment loop](breeder/series.py)

<details>
<summary>Current experiment · population search and crossover</summary>

The separate local study starts both strategies with the same ten candidates. Each generation shuffles them into five pairs. Each pair's training winner survives and produces a child. On crossover steps, Qwen also sees the other candidate's task prompt and can combine useful rules from both. A separate validation set selects the best policy seen so far. The results below cover the earlier single-parent study.

</details>

## Earlier single-parent study · 10 paired seeds

**No sustained advantage in the first paired study.** On eight public cases across ten seeds, both optimizers finished at **46.25%** (37/80), below the original 50%. The recursive variant won four pairs, tied two and lost four. This earlier experiment used a different prompt and dataset from the 48-case comparison.

| Strategy over 12 generations | What Qwen edits | Tokens used |
| --- | --- | ---: |
| Fixed Improver | The routing instruction | 213,891 |
| Recursive self-improvement (RSI) | The routing instruction and its editor instruction | 379,689 |

Each strategy proposed 12 changes per seed. RSI spent 26,084 tokens directly on editing its optimizer. It improved on the selection examples, but those gains did not carry over. Each seed reused the same eight evaluation cases, so the study measures sensitivity to the optimizer seed on a small sample.

[Earlier learning curves](site/qwen-generations.svg) · [Per-seed results](breeder/results/series-01.json) · [Adaptation of Promptbreeder](breeder/README.md)

## Run locally

Replay the six-generation pilot and verify its recorded decisions with Python 3.12 from the repository root. No model download, database or credentials are required.

```sh
python3 -m breeder.audit breeder/results/pilot-01
python3 -m http.server 8000 --bind 127.0.0.1 --directory site
```

Open [localhost:8000](http://127.0.0.1:8000/). The site displays recorded inferences. To generate new ones, follow the [local Qwen guide](breeder/README.md). The public repository includes the pilot traces and aggregate control results. The 48-case replication set stays private.

## Engineering

- [Prompt evolution](breeder/evolution.py) pairs a task prompt with its editing instruction. [Offline replay](breeder/analyze.py) checks request hashes, selection decisions, and token accounting.
- [Support workflow](docs/support.md) runs an async Python application with LangGraph, PostgreSQL, Telegram and a CLI. A separate scripted demo exercises failure analysis, replay, regression checks and rollback.
- [Release controls](afterhours/meta.py) version optimizer changes separately from support memory. The routing experiments cannot deploy changes to that workflow.

The simulation draws on public ARBI Exchange information. It has no affiliation with the exchange and handles no real payments. Use fictional data only.

The optimizer adapts [Dylan Banarse’s Promptbreeder](https://github.com/dylski/promptbreeder) under its [MIT license](breeder/LICENSE). See [Fernando et al., Promptbreeder](https://arxiv.org/abs/2309.16797) for the original method.
