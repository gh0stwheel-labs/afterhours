# Recursive self-improvement protocol

**Question.** At the same resource ceiling, can an optimizer that edits its own procedure improve downstream task completion per dollar over a frozen copy? The mechanism is testable even when the observed difference is zero or negative.

## What can change

One [Improver](../afterhours/improver.py) does the analysis and calls the same Reflector for both targets. In round t its policy Iₜ chooses evidence, proposes one Support edit and then proposes an edit to Iₜ itself. Both calls use Iₜ's hypothesis, edit and memory instructions. Only a validated successor can become the parent of the next self-edit. A fixed algorithm that merely proposed new Support rules would lack this last step.

| Target | Allowed intervention | Evidence |
| --- | --- | --- |
| Support | Add, replace or retire one trigger, action and guard rule | Cited Experience events and a pre-decision checkpoint |
| Analysis | Order a subset of four diagnostic instructions | Same visible trajectories for each policy |
| Hypothesis and edit prompts | Compose ordered clauses from two independent vocabularies | Cited failures and the current Support proposal |
| Optimizer memory | Select and order up to six procedural lessons | Rationale, predicted effect and counterexample |
| Search | Sort by step, severity or category and supply 1 to 10 findings | Same unfiltered pool before the policy selects examples |

The prompts are assembled from reviewed clauses. Free-text rationale is retained as evidence and never compiled into an instruction. Extra keys, unknown clauses, repeated entries, missing grounding and foreign trace IDs cannot activate an edit. There is no model-generated code, shell access, arbitrary tool definition or change to model weights. The vocabulary limits what can be discovered.

The frozen parts include the [evaluator and release gate](../afterhours/evaluation.py), [business tools](../afterhours/agent.py), knowledge, model and pricing configuration, authorizations, spend controls, rollback and benchmark protocol. Normal Dream jobs snapshot the active optimizer when enqueued. The benchmark creates isolated Support versions and never moves the Support pointer. Optimizer activation is a separate audited transaction. A revision check catches concurrent rollback even when the version ID returns to its previous value.

## Paired design

The suggested pilot comprises three complete manual rounds in one scope. Round one measures the shared initial policy. Rounds two and three allow a previously accepted mutation to affect the comparison. Precommit to the horizon before viewing Live results. A distinct study requires a new scope. Keep all failures in the record.

1. Pin the initial Support snapshot S₀ and Fixed policy I₀ for the study. Record the pre-round incumbent Iₜ. Hash code, lockfile, prompts, public data, knowledge, model settings and ordered panel contents. Each Live round reserves two disjoint panels before inference. A failed round consumes its pair. No private example is available to the optimizer.
2. Generate four Experience trajectories once from S₀. Fixed and incumbent each analyze the same observations and can propose one Support change. Exactly identical policies share the result. No previously improved Support version can give one arm a head start.
3. The incumbent uses its own strategy, selected findings, current lessons and its own proposed Support edit to propose I′. I′ gets the same original S₀ and trajectories for its own downstream attempt. New information from Regression, selection and holdout never enters these prompts. If there is no actionable evidence, allow abstention.
4. For each distinct proposal, replay its earliest affected decision on the cited thread. Apply the existing mandatory Regression suite and eight-group selection gate. A failed change leaves S₀ as the arm's effective policy. A repeated Support change cannot demonstrate an incremental gain. A new strategy requires its downstream edit to pass the gate and then win at least two paired groups over the incumbent's effective policy, lose none and gain at least 10 percentage points. Freeze the selection record.
5. Evaluate the two **pre-round** effective policies from I₀ and Iₜ on a separate eight-group holdout against S₀. Identical effective Support policies share the rollout. The first round is a common control by construction. A winner from step 4 can affect this endpoint only in a subsequent round. The final round's mutation incurs cost even though its future effect is unobserved.
6. Persist decisions, evidence, usage and versions. An incomplete round, inconsistent shared baseline, unresolved bill, deadline, stale revision or invalid judge pair prevents activation. Holdout scores do not rank or select mutations. Incomplete measurements stay visible and invalidate the overall comparison. A manual rollback intervenes in the experiment and must be disclosed when interpreting later rounds.

Each comparison uses the same frozen rubric, blind AB and BA order, evidence checks and deterministic environment assertions as ordinary Dream. The judge must differ from the Reflector and Support model IDs. Diagnosis and judging use separate requests to the configured Judge model. Common model-family errors, simulator behavior, stochastic rollouts and time drift remain possible. A repeated control verdict that changes across pairings invalidates the round. Live providers can change behind a model ID. The persisted experiment supports audit and replay of decisions, with no claim of bitwise reproducibility of model outputs.

## Cost and estimands

A round is one Dream job. The [ledger](../afterhours/meta_metrics.py) first runs the existing reservation and daily checks. In the same transaction it vetoes an overrun of either half of the cycle limits. Both arms receive the same ceiling. With the supplied profile this is 150 generation equivalents, 1,000,000 tokens and USD 1 per arm within 300 generations, 2,000,000 tokens and USD 2 overall. The common wall-clock deadline is 900 seconds. USD 5 per UTC day covers all Live jobs in the database. Every role and retry is charged. A shared generation counts as one physical call and half a call per arm. Neither side can spend the other's unused half.

Both candidate search policies have one downstream proposal, the same data, tool limits, maximum turns and gate. The adaptive arm also pays for the self-edit and additional challenger analysis, generation, rollout and judging. Common S₀ work is split. A reference generated solely for a challenger is charged to the challenger. The meta overhead is a subset of adaptive spend. Equal ceilings allow different realized usage. A branch can stop early or leave capacity unused. The fixed arm does not convert spare budget into extra search attempts. The comparison concerns this one-proposal protocol.

For round t, let Dₐₜ be the difference in holdout completion rates between arm a and S₀. Let Cₐ be all measured USD for that arm, including partial rounds. The summary retains fractions as exact strings.

| Metric | Definition |
| --- | --- |
| Completion gain per USD | Sum of complete Dₐₜ divided by Cₐ. A rate of 1 means one full unit of completion fraction per USD |
| Quality gain per iteration | Mean Dₐₜ and its ordered series, always relative to the same S₀ |
| Successful hypothesis fraction | Support gate passes divided by non-abstaining Support proposals on complete rounds |
| Regression frequency | Proposals with a regression loss, selection loss or critical failure divided by proposals. Holdout losses are reported separately |
| USD per accepted improvement | Cₐ divided by the number of gate passes. The optimizer section also reports incremental meta spend per activated successor |
| Paired advantage | Mean of adaptive minus fixed completion on the same groups. Also reported excluding round one, irrespective of whether a mutation won |

Optimizer hypotheses count candidate versions that differ from their parent in completed rounds, including those that induce identical Support behavior. They need not be globally unique. Paired losses or challenger regressions count as meta regressions. Zero or unknown cost and empty denominators produce null where the ratio is undefined. A paid preflight is separate setup, itemized once in the forecast and in its own usage report. Provider usage times the configured tariff can differ from an invoice. The optional Langfuse exporter receives stage and usage metadata. The PostgreSQL ledger drives admission.

These results are descriptive. Each unique group has equal weight. Fresh groups across rounds can differ in difficulty. Repeated fixture groups are scripted checks. Treating them as independent samples would inflate the evidence. A positive observed delta alone does not establish general superiority. A stronger claim would require independent scenario review, replication across starting Support versions and domains, and a predeclared sampling and inference plan.

## Runbook

After the [initial build and migration](../README.md), these commands need no API credentials.

```sh
docker compose run --rm app meta-run --scenario neutral --rounds 3
docker compose run --rm app meta-run --scenario repair --rounds 3
docker compose run --rm app meta-budget --rounds 3
docker compose run --rm app meta-inspect --scope SCOPE_ID
docker compose run --rm app status
```

Each fixture invocation creates a new scope. Neutral is the negative control. Repair deliberately models an optimizer prone to overgeneralization. Use the printed study ID for inspection. The local JSON contains the study, policy lineage, Support versions, lessons, per-step diagnoses, edits, selection, traces, reversed judgments, per-call ledger and audit history. Keep all exports private. The worker can purge scopes after TTL. Keep the export, private templates and matching source revision for reproducibility.

Live requires a private OpenAI key, a visible account model for each configured ID and a successful metered meta probe. See [operator settings](operator.md). Telegram credentials are unnecessary here. Check account visibility with `docker compose run --rm app models` and optionally `docker compose run --rm app langfuse`. Keep the persistent Live flags off. The prepared local DB has three dedicated pairs and an independent ordinary Dream panel. A fresh clone needs new templates in the [private format](research.md). Each pair requires eight selection and eight holdout parents. Reserve only unused panels in the intended order.

```sh
docker compose run --rm worker meta-seal --selection private/meta-1-selection.json --holdout private/meta-1-holdout.json
```

The template validator checks schema and exact group, ID and opening overlaps within a comparison. The spent registry excludes previously sealed parent and opening hashes. Semantic independence needs separate review. The evaluator file mount is private to the worker. Local DB operators are trusted.

**Paid commands, only after authorization.** First run the seven-generation capability check including the self-edit schema. Require `probe_ok` and review the cost before the first manual round. Each invocation of the second command starts or resumes exactly one round. Do not schedule it. Run subsequent rounds only after reviewing the pilot and authorizing their cost.

```sh
docker compose run --rm -e LIVE_CLI=1 -e LIVE_DREAM=1 app preflight --meta
docker compose run --rm -e LIVE_CLI=1 -e LIVE_DREAM=1 app meta-run --mode live
```

Use the same live CLI scope throughout the study before its 24-hour expiry. Code or configuration drift invalidates the protocol. A terminal incomplete round writes its evidence before returning a failing exit status. A process interruption leaves the job resumable within its original deadline. Unmeasured reservations block publication. A new invocation after a terminal decision consumes the next panel. Use inspection to reread results without starting work.

To restore an optimizer ancestor, use the scope and a version ID from the export. A rejected sibling or a version from another scope is ineligible. This leaves Support untouched.

```sh
docker compose run --rm app meta-rollback --scope SCOPE_ID --version ANCESTOR_ID
```

## Research lineage

* A self-applied improvement operator can be assessed through downstream utility under limits. We constrain its output to a typed data structure. [STOP](https://arxiv.org/abs/2310.02304) and [utility implementation](https://github.com/microsoft/stop/blob/main/tasks/meta_optimization/utility.py).
* The agent and the routine that changes it can evolve together. Here they have independent version histories and only the optimizer pointer can change during the study. [HyperAgents](https://arxiv.org/abs/2603.19461) and [generation loop](https://github.com/facebookresearch/HyperAgents/blob/59a68f672dfb92c74aeb7e61535d776fb36e172d/generate_loop.py).
* Admission is kept outside the editable policy and charged before each attempt. [Dream-RSI admission logic](https://github.com/juanmackie/pi-Dream-RSI/blob/fd0505e56f1738bbe33ae53b1181a2ce8db4b28b/extensions/pi-dream-rsi/engine/admission.ts).
* Trajectory feedback informs proposals separately from validation. We retain one incumbent and one challenger per round. [GEPA optimization engine](https://github.com/gepa-ai/gepa/blob/787d151907eaed16c68385b7e00fefbb2b8cf937/src/gepa/core/engine.py).
