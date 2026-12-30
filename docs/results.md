# Sandbox verification · 2026-12-29 UTC

This is the original Support-only run. See the [subsequent recursive comparison and budget](meta-results.md).

**Независимая демоверсия · Только вымышленные данные**

The checked-in fixtures demonstrate the learning and release mechanism. No live model improvement has been established.

| Measured execution | Useful rule | Overbroad rule |
| --- | --- | --- |
| Experiment | `8dc21c0e24e2446fae52dc97b484e8ff` | `99cf34729dc54e4184a8a0e9f49b099a` |
| Scope | `ec4466478eff4e3d936c02b8ec23b72f` | `2e2e40b963384cc293f7547893b5c2e1` |
| Experience analyses | 4 | 4 |
| One-step replay | Fixed | Fixed |
| Regression | 8 passed | First guard failed, stopped |
| Fixture comparison | 2 wins, 0 losses, 5 joint successes, 1 joint failure | Skipped |
| Scripted provider calls | 116 | 22 |
| Decision | Promote in temporary scope | Reject and retain baseline |
| Active version | `0ffc83e19dc3476786c85de4f431886d` | `327a9938afe749bf8a7fb6274b8e594b` |

The first script produced 5/8 completed tasks for baseline and 7/8 for the candidate. The difference of 2/8 equals 25 percentage points. The second script elicited an unnecessary clarification despite a stated purchase. The comparison sample size there is zero. A zero completion rate would misrepresent the early stop.

The live billing ledger contained zero calls, zero reserved USD and zero measured USD. Local tokenization priced the scripted workload at approximately $0.0764 using the configured tariffs. Using the same inputs and 4096 output tokens per call would cost approximately $1.0013. These scenarios exclude capability probes and cannot predict live trajectory lengths, early stops, cache activity, retries or reasoning tokens.

## Checks

* Clean named PostgreSQL 16 volume, idempotent migrations, separate test schema, Docker Compose builds for CLI, bot and worker. The worker started and was stopped after the smoke test.
* 64 pytest cases passed, including all 17 supplied gate vectors. Ruff lint and formatting passed. Strict mypy passed for 15 source files.
* The tests cover isolated prefixes and tools, changed payment instructions, mandatory failure priority, repeated deliveries, worker contention, restart, reset during a request, stale baseline, rollback, scope separation and TTL cleanup.
* Loopback HTTP tests exercised both OpenAI Responses and Chat Completions, model lookup, native tool calls, input counting, all roles, order reversal, malformed output, timeout, HTTP 429 and cost controls. Backend tests also exercised Telegram navigation with synthetic updates and telemetry with a captured exporter.
* Re-exporting the first experiment through inspect preserved its SHA-256. SQL confirmed the active pointers for both decisions. CLI rollback was exercised in a separate test scope. Disabled preflight exited with paid_disabled.
* One private panel was sealed. Its eight reviewed template parents have not been used in model comparisons. Independence of the underlying logic requires further review.
* OpenAI account availability, live generation, actual provider invoices, Langfuse delivery, Telegram delivery and VPS operation remain unverified. No public deployment or publication was performed.

The working directory contains full JSON exports in `reports/<experiment-id>.json` and `reports/acceptance.log`. They are ignored by Git. Run the README commands to regenerate local evidence with new IDs. After the 24-hour scope lifetime, the exported files still contain the audit evidence, while database-backed inspect and rollback require retained rows.
