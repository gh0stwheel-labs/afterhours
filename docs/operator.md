# Operating Afterhours

**Независимая демоверсия · Только вымышленные данные**

## First local run

For the recursive comparison, use the [RSI runbook](meta.md#runbook). It requires `preflight --meta` and a separate pair of private panels per round. Run the recursive study before a standalone Support release if the intended starting point is empty memory.

Use the Compose setup in the [README](../README.md). Preserve any existing `.env`. The CLI, worker and bot read the same environment. A fresh clone needs its own private evaluation panel. In the prepared workspace one unused panel is already sealed. Check the local state without transmitting anything.

```sh
docker compose run --rm app status
docker compose run --rm app budget
```

The budget command prices the complete public scripted workload in its own disposable scope using local o200k_base tokenization of serialized requests and replies. It reports a scenario with the scripted output lengths and a second one with the maximum output on every call. It excludes the separate capability check. The live model may take different actions, stop early, use reasoning tokens or retry. Neither figure is a quote or a cap. Tokenizer data is cached in the image at build time.

## Account checks and a single manual experiment

1. Put the OpenAI key in `OPENAI_API_KEY` in the private `.env`. Keep the three LIVE flags at zero. Leave the judge credentials empty for the same account. Add `LANGFUSE_BASE_URL`, `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` to export traces. Never paste keys into chat, a command line, reports or the example file.
2. Check account visibility. The models command retrieves each configured model and fails on a missing ID or access error. It does not request a generation. The Langfuse authentication check is separate and optional for local work. Neither command changes the model configuration.

```sh
docker compose run --rm app models
docker compose run --rm app langfuse
```

3. Verify that `available_panels` is positive. When it is zero, review and prepare new templates as described in the [protocol](research.md). Import them with the evaluator container only. Skip this import for the pre-sealed local panel.

```sh
docker compose run --rm worker seal --file private/panel.json
```

4. **Paid boundary.** Run the following commands only after approval to spend. The flags apply only to each short-lived CLI container. They do not enable the Telegram bot or a scheduler. The first command tests native tool calling, structured replies, the simulator, trajectory analysis, reflection and blind evaluation with synthetic data. It normally makes six generations plus input-count requests. Schema retries can add calls. Inspect the saved usage and require `probe_ok` before the experiment. The second command runs one cycle, prints its ID and saves its JSON including invalid results. Both commands print an offline scenario estimate and check model availability before generating.

```sh
docker compose run --rm -e LIVE_CLI=1 -e LIVE_DREAM=1 app preflight
docker compose run --rm -e LIVE_CLI=1 -e LIVE_DREAM=1 app experiment
```

Use the same command after an interruption to resume the pending job within its original deadline. Completed trials and pairs are reused. An unknown external outcome retains its reservation and prevents release. After a terminal decision a new invocation creates a new experiment. Re-run the capability check after code, prompt or model configuration changes. No automatic model substitution is implemented.

5. Review the local report for any content unsuitable for display. To save a Russian, read-only walkthrough of the observed live experiment, explicitly select its ID. The Telegram command is `/recorded`. The walkthrough excludes the private evaluation transcripts. This is a public demo surface for anyone with bot access. Full JSON exports remain local and can contain the private panel. Never publish them by default.

```sh
docker compose run --rm app inspect --experiment EXPERIMENT_ID
docker compose run --rm app record --experiment EXPERIMENT_ID
```

## Configuration and metering

| Variables | Initial settings |
| --- | --- |
| OPENAI_BASE_URL, API_STYLE | https://api.openai.com/v1, responses |
| SUPPORT_MODEL, SIMULATOR_MODEL, REFLECTOR_MODEL | gpt-6-luna |
| JUDGE_MODEL | gpt-6.1-terra for analysis and comparison |
| JUDGE_BASE_URL, JUDGE_API_KEY | Optional dedicated judge endpoint and key |
| CONTEXT_TOKENS, OUTPUT_TOKENS | 32768 total per request including room for up to 4096 output tokens |
| CHAT_TOKENS, CHAT_USD | 100000 tokens and 0.10 USD per conversation |
| CYCLE_TOKENS, CYCLE_USD | 2000000 tokens and 2.00 USD per job, including every role and retry |
| DAILY_USD | 5.00 USD per UTC day across live jobs and chats in this database |
| CYCLE_CALLS, CYCLE_SECONDS | 300 generations and 900 seconds from enqueue |
| LLM_CONCURRENCY, DREAM_CONCURRENCY | At most four concurrent LLM requests and one running cycle per database |
| INPUT_MARGIN_PERCENT | 10 percent added to the current input before reservation |
| LIVE_CHAT, LIVE_DREAM, LIVE_CLI | All off. No paid timer exists |
| TELEGRAM_ALLOWLIST | Comma-separated numeric Telegram IDs. Empty denies everyone |
| OWNER_SECRET | Private random HMAC key for Telegram ownership |
| TTL_HOURS | 24 hours from creation of a personal scope |

The [Responses input count](https://developers.openai.com/api/reference/resources/responses/subresources/input_tokens/methods/count) uses the same input, instructions, schema and tools as the generation. The program rounds the count plus margin upward and reserves it with the maximum output. It checks the context cap, aggregate token limits, caller permission and both USD ceilings under a PostgreSQL lock. It never automatically raises them. The response usage replaces the reservation on success. Errors with unknown billing keep the reservation. Each attempt has its own row. The reservation is conservative about cache writes. Responses uses standard service, disabled truncation, store=false and explicit cache mode without breakpoints.

`MODEL_PRICES` contains USD per million tokens. The standard input, output and cached rates are 0.10 / 0.50 / 0.01 for [Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) and 1.00 / 5.00 / 0.05 for [Terra](https://developers.openai.com/api/docs/models/gpt-6.1-terra). Thirty-minute writes have separate rates of 0.125 and 1.25. Verify [pricing](https://developers.openai.com/api/docs/pricing) before spending. Change rates when changing models. The default USD accounting uses decimal arithmetic on reported input, output, cache reads and writes. This is a tariff calculation. Actual invoices can differ due to account-specific charges. The ledger covers this installation only.

For other OpenAI-compatible services set `API_STYLE=chat` and use an endpoint supporting Chat Completions, native tools, strict JSON schema and usage. This mode estimates serialized inputs with the local tokenizer. Provider tokenization can differ. It cannot guarantee an absolute provider-side maximum. Configure account-side spending controls as well. Optional `COST_SOURCE=provider` requires a compatible chat provider returning usage.cost in USD. Missing required usage blocks promotion. No external compatible provider was tested. Seed is optional in chat mode and rejected in Responses mode.

## Telegram, privacy and telemetry

The bot uses private text messages and reply keyboards. Set `TELEGRAM_TOKEN`, `OWNER_SECRET` and `TELEGRAM_ALLOWLIST` privately. Paid chat requires LIVE_CHAT=1. Paid manual Dream requires LIVE_DREAM=1 plus a matching ID and an interactive confirmation. CLI permissions are independent. Non-allowlisted visitors remain in the fixture sandbox. To test a newly promoted lesson start a new chat in the corresponding mode.

The bot warns that free text can be sent to external language models and that redaction is imperfect. Deterministic patterns mask recognized email addresses, phone numbers, cards, account numbers, documents, handles, some names and credentials before model calls or persistence. Placeholders are typed. No dictionary of originals is stored. Ambiguous sensitive input can be rejected. Novel formats, split identifiers, obfuscation and identifying context may survive. Long amounts may be over-masked. The application cannot remove the original message from Telegram. Personal chats are excluded from training and from the public walkthrough. Experiments use synthetic conversations only.

Langfuse receives pseudonymous trace and session identifiers, model, arm, version, elapsed times, usage, costs, tool names and gate outcomes via explicit instrumentation. The default exporter sends no user content. Export is best effort. Keep Langfuse retention and access controls separate from PostgreSQL TTL. The worker purges expired scopes including LangGraph checkpoints. If the worker is stopped run `docker compose run --rm app purge` manually. The user-independent showcases, private panel registry and local exports have separate lifetimes. Protect the host volume, exports and backups. Rotate secrets outside the repository.

## One VPS

Use a private Linux host with Docker Compose v2. Create a private checkout, set a unique PostgreSQL password before first initialization, and restrict `.env` to its owner. The application containers run as UID 1000. Give that UID write access to `reports/` and read access to the evaluator file only in the worker. Keep `private/` and `reports/` out of Git. The default database has no published port. Long polling needs outbound connectivity and no public webhook. Back up the named database volume before migration. Build, migrate, test, run the demo, then start bot and worker. Inspect logs and use /start from a private test chat. A fresh environment must run its own preflight before paid work.

For updates stop bot and worker, retain the database volume, rebuild, migrate, test and start the processes. Use the CLI rollback for memory changes. A code rollback requires a compatible image and database schema. Avoid destroying the named volume when stopping the stack. No external deployment or repository publication is automated.
