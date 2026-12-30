# Four local generations with Qwen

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

## Full study

The planned hybrid study assigns local Qwen to generation and a separate GPT model to blind scoring. It still needs the local adapter integrated into the metered benchmark and a successful capability check. The current provider routes analysis to the Judge endpoint as well. Review that routing before any paid run. Keep the independent Judge requirement, both scoring orders, new private panels and the hard resource limits. Compare token consumption and elapsed time alongside external API spend. The existing cloud cost projections are specific to the original all-cloud configuration.
