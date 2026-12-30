# RSI pilot verification · 2026-12-30 UTC

**All model responses in these runs were scripted.** The graph, rollout environments, checkpoints, judges' order reversal, release checks, accounting, PostgreSQL persistence and version changes ran in the application. No live model ran. No empirical benefit of recursive self-improvement has been established.

[Protocol and launch commands](meta.md) · [Russian walkthrough](demo-ru.md) · [Support-only verification](results.md)

## Observations

The initial Support policy solved 5/8 scripted transfer tasks. The same starting policy was used at every iteration. A change selected at the end of a round can first contribute to the measured comparison in the next round.

| Script | Round | Fixed | Adaptive | Optimizer decision | Physical calls | Of which meta |
| --- | ---: | ---: | ---: | --- | ---: | ---: |
| Neutral | 1 | 7/8 | 7/8 | Same downstream rule | 170 | 6 |
| Neutral | 2 | 7/8 | 7/8 | Same downstream rule | 170 | 6 |
| Neutral | 3 | 7/8 | 7/8 | Same downstream rule | 170 | 6 |
| Repair | 1 | 5/8 | 5/8 | Promote successor for round 2 | 160 | 106 |
| Repair | 2 | 5/8 | 7/8 | Same downstream rule | 197 | 6 |
| Repair | 3 | 5/8 | 7/8 | Same downstream rule | 197 | 6 |

In the neutral script both arms passed the Support gate on all three attempts. Their mean gain over S₀ was 1/4 per round. No optimizer was promoted. The adaptive arm spent 18 extra scripted calls without gaining a task.

In the repair script the initial optimizer always proposes an overbroad clarification rule. Regression blocks that rule. A self-edit adds the optimizer lesson to protect already known facts and changes the analysis clauses, proposal clauses and evidence selection. The script maps that lesson to a narrow Support intervention. It passes the gate and improves two selection groups without losses. The new optimizer then authors its own next edit. Changing evidence order and count yields the same Support behavior, so the successor stays active.

| Repair metric | Fixed | Adaptive |
| --- | ---: | ---: |
| Accepted Support hypotheses | 0/3 | 2/3 |
| Proposals exhibiting regressions | 3/3 | 1/3 |
| Mean transfer gain per iteration vs S₀ | 0 | 1/6 |
| Transfer losses vs S₀ | 0 | 0 |
| Attributed call equivalents | 140 | 414 |

One of three proposed optimizer versions was activated. The mean paired difference was 1/6 across all rounds and 1/4 after the common initial round. The repair script explicitly constructs this effect. The same small public panels recur, so these observations cannot be treated as independent trials. Measured paid spend and pending spend were both USD 0. Ratios involving a monetary denominator or a cost per accepted improvement are undefined for Fixture.

## Estimated Live cost

The offline projection tokenized serialized request shapes, tool definitions, structured schemas and scripted outputs with o200k_base. The supplied uncached input and output rates per million tokens were USD 0.10 and 0.50 for Luna, USD 1 and 5 for Terra. Cost estimates below are rounded to four decimal places. The exact saved projection is in the private local file `reports/meta-budget.json`. The projected setup cost for seven capability generations is USD 0.0027. Only the last column includes setup.

| Workload | Completed rounds | Generations | Fixed USD | Adaptive USD | Meta subset USD | Total with one setup USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Neutral | 3/3 | 510 | 0.1630 | 0.1806 | 0.0175 | 0.3463 |
| Repair | 3/3 | 554 | 0.1081 | 0.3125 | 0.0863 | 0.4233 |
| Distinct rules, stopped | 0/3 | 226 | 0.0501 | 0.1177 | 0.0676 | 0.1706 |

The third path is a stress test. Two different Support edits both passed the gate and tied on selection. The adaptive side reached 150 of 150 call equivalents during transfer while Fixed used 76. The experiment preserved the intermediate selection, returned insufficient evidence and could not publish. Its price covers the attempted portion only.

With the same input shapes and 4,096 output tokens per generation, the uncapped arithmetic is USD 4.5367 for neutral and 5.6463 for repair, excluding setup. Two repair rounds would individually exceed USD 2. These hypothetical workloads would be interrupted. A real provider can change output lengths, tool choices, reasoning, cache use, retries, elapsed time and even whether a hypothesis is generated. The projections do not bound those effects.

Each paired round has its own hard USD 2 cap. Three such caps sum to USD 6 across jobs, with a separate USD 5 daily ceiling and no automatic increase. The preflight also draws on the daily ledger. Authorizing one round does not authorize a three-round batch. None was authorized or run here.

## Reproduction record

* The two saved local reports use scope IDs `0bac935c48b342448d7508b2d34f73f7` (neutral) and `9e1c8dc11bb6408fa49e99aac0081e96` (repair). A fresh invocation uses new IDs. The repair JSON exported twice from PostgreSQL had the same SHA-256, `b764c44da96b3456904a79563e9ca4caac376a510fba8bf54e445c8b13681540`.
* Verified all six code, knowledge and prompt manifests against the local project, all strategy hashes, parent pointers and call counts. The unchanged Support demo still promoted the narrow intervention and rejected the broad one.
* Docker Compose built app, worker and bot. The suite passed 95 tests in an isolated PostgreSQL schema, including loopback Responses requests, model schemas, matched limits, rollback, data separation, an interrupted mutation, invalid verdicts and stale publication. Ruff and mypy passed.
* Three fresh pairs of eight selection and eight holdout groups are sealed locally. The standalone Support panel remains unused. Labels and raw exports are excluded from Git. Exact duplicate checks do not resolve all semantic correlations.
* The paid CLI guard returned `paid_disabled`. Live usage, model availability for the account, actual completion quality, invoices and external Langfuse delivery remain unverified.
