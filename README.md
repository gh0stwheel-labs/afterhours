# Afterhours

**Can a local support agent improve the instructions it uses to improve itself?**

[Interactive demo](https://gh0stwheel-labs.github.io/afterhours/) · [Демо на русском](https://gh0stwheel-labs.github.io/afterhours/ru.html) · [Experiment guide](breeder/README.md) · [Architecture](docs/support.md#architecture)

A customer asks how to pay a deposit. Should the agent ask what the payment is for, continue a rental, or help with a purchase? Afterhours uses this routing problem to study prompt evolution with **Qwen3 4B running locally through llama.cpp**. The model weights stay frozen.

## Results · 10 paired seeds, 20 generations

**Recursive self-improvement (RSI) averaged 68.54% first-action accuracy. Fixed averaged 62.50%.** RSI won six pairs, lost three and tied one. The observed lead of **6.04 percentage points** varied across seeds. The two-sided exact sign test gave *p* = 0.508, so the study does not establish a consistent advantage.

Fixed evolves the routing prompt. RSI can also rewrite the instruction that generates those edits. Both start from the same ten candidates within each pair. Each run uses the same 48 English requests, giving 480 decisions per strategy at the final checkpoint.

![Mean accuracy and paired final differences for the ten seeds](site/population.svg)

| Metric | Fixed | RSI |
| --- | ---: | ---: |
| Final accuracy · generation 20 | 300/480 · 62.50% | 329/480 · 68.54% |
| Sample standard deviation across seeds | 10.21 pp | 7.31 pp |
| Mean of each seed’s peak accuracy | 66.25% | 71.25% |
| Highest observed score on one seed | 37/48 · 77.08% | 39/48 · 81.25% |
| Tokens after shared initialization | 3,502,966 | 3,838,939 |

RSI used **9.59% more tokens** after initialization. Its mean accuracy lagged Fixed at generations 10 and 15 before pulling ahead at generation 20. Peaks and running maxima describe the five measured checkpoints only. They never guide selection.

[Explore all seeds](https://gh0stwheel-labs.github.io/afterhours/#rsi) · [Per-seed scores and costs](breeder/README.md#population-study) · [Download aggregate data](breeder/results/population.json)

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

Each generation shuffles ten candidates into five pairs. The winner of each tournament survives and proposes a child. On crossover steps, Qwen can combine rules from both parents. Only the RSI arm can pass an edited editor prompt to the next generation.

```mermaid
flowchart TD
    A["10 prompt pairs"] --> B["5 tournaments on 12 training cases"]
    B --> C["Keep the winners"]
    C -->|Fixed| D["Reuse the editor"]
    C -->|RSI| E["Rewrite the editor on alternating slots"]
    D --> F["Generate child task prompts"]
    E --> F
    F --> G["Winners and children"]
    G --> A
    G --> H["Track the best policy on 8 validation cases"]
    H --> I["After selection, test 5 checkpoints on 48 cases"]
```

**Where recursion happens.** An inherited editor shapes future prompt changes and can itself be rewritten again. The scorer, labels, schedule and model weights stay fixed. Only the 12 training examples provide error feedback. Validation ranks policies separately. Test outcomes never feed back into either step.

[Population search](breeder/population.py) · [Protocol](breeder/population.md) · [Offline audit](breeder/population_report.py)

## Earlier single-parent study · 10 paired seeds

**No sustained advantage in the first paired study.** On eight public cases across ten seeds, both optimizers finished at **46.25%** (37/80), below the original 50%. The recursive variant won four pairs, tied two and lost four. This earlier experiment used a different prompt and dataset from the 48-case comparison.

| Strategy over 12 generations | What Qwen edits | Tokens used |
| --- | --- | ---: |
| Fixed Improver | The routing instruction | 213,891 |
| Recursive self-improvement (RSI) | The routing instruction and its editor instruction | 379,689 |

Each strategy proposed 12 changes per seed. RSI spent 26,084 tokens directly on editing its optimizer. It improved on the selection examples, but those gains did not carry over. Each seed reused the same eight evaluation cases, so the study measures sensitivity to the optimizer seed on a small sample.

[Earlier learning curves](site/qwen-generations.svg) · [Per-seed results](breeder/results/series-01.json) · [Adaptation of Promptbreeder](breeder/README.md)

## Run locally

Rebuild the final figure from public counts, then verify the separate six-generation pilot with Python 3.12 from the repository root. No model download, database or credentials are required.

```sh
python3 -m breeder.population_plot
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
