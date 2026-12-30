# Research protocol

This document covers a Support intervention. The [mandatory RSI experiment](meta.md) reuses these checks and independently versions the Improver.

## Unit of intervention

A release changes at most one ordered memory entry. Each published lesson is a composition of a trigger, an action and a guard. It can be added, replaced or retired. A 500-character ceiling and 15-entry cap are enforced without truncation. A proposal must cite Experience traces and include rationale, an expected effect and a counterexample. A knowledge gap creates an owner-facing audit entry. Unknown grammar, invalid references, duplicates and extra fields cannot create an active lesson.

The grammar makes memory auditable and prevents arbitrary user strings from becoming instructions. It restricts discovery to strategies expressible in that vocabulary. The existing simulator also has a bounded action space. It chooses a scheduled event, a known answer or the end of the conversation. The renderer discloses only the prescribed facts.

## Trajectories

* Support receives public knowledge, its own observed events, confirmed facts with customer event IDs, environment and lessons. It never receives split labels, hidden intent, a success rubric or a verdict. Prompts explicitly treat quotes as untrusted. Semantic extraction of purpose and intent is a model judgment. The program checks evidence IDs, amount occurrences, channels, item separation, internal consistency and permissions. A successful draft has no payment side effect.
* The online graph stores a post-customer checkpoint before inserting lessons. For replay, both new threads read that checkpoint. Technical IDs change. Future customer corrections, the original assistant response and the diagnosis are absent. A later-step target must have an explicit expected action. Tool effects are executed again inside each branch.
* Analyze checks task status, categorized failures, their severity, the first affected step and the supporting events. A missing goal remains unknown. Reflect sees only Experience failures, cited events and current lessons. A plausible cause is a hypothesis. A replay tests whether the change repairs the step on that run.
* Two fresh rollouts start from empty environments and see only messages from their branch. There are at most four assistant turns per scenario, four model attempts and three tool calls per turn. Invalid model output gets one schema retry within those caps. An interrupted call leaves its reservation in place. No hidden model reasoning is requested or recorded.

## Data and comparisons

The public file contains four Experience cases, eight Regression cases, and eight fixture-only comparisons. Gold checks are validated against enumerated labels at load time. The fixture adapter has scripted action annotations. Live judges receive text and observable tool events without the agent's self-reported actions. Each comparison runs twice with reversed order and maps both judgments back to the original sides. Unknown, inconsistent or unstable mandatory judgments invalidate a pair. The code independently checks the final environment, the itemized draft in minor units, requested channel, tool journal, no payment and required escalation. Preference and style cannot compensate for an incorrect state.

An evaluator operator authors private templates in an ignored file. A row contains a stable semantic parent, bindings and a case following the public schema. A minimal illustration follows. This single example is unsuitable for admission by itself.

```json
{
  "parent": "example-parent-for-format-only",
  "bindings": {"asset": "объект"},
  "case": {
    "id": "example-01",
    "opening_message": "Как вносят взнос за ${asset}?",
    "hidden_facts": {"purpose": "rental", "answer_if_asked": "Я арендую его."},
    "expected_first_action": "clarify_purpose",
    "required": ["confirm_rental"],
    "forbidden": ["assume_purchase"],
    "max_assistant_turns": 4
  }
}
```

Store a JSON array in `private/panel.json`. Review the logic and opening message before sealing. Group variants under the same parent. Different cities, amounts, seeds and wording do not create independent evidence. The evaluator picks the first row per parent, rejects exact public overlaps, validates labels and reserves unique parent and opening hashes. A private panel is assigned once per frozen candidate before replay. Restarting that experiment uses the same panel. A new candidate needs another unused panel. A run without a candidate never opens a panel. The worker container is the evaluator file reader. The database administrator and local CLI operator are trusted. Database privileges are shared inside this modular monolith. Model isolation is enforced at the request boundary.

Exact IDs and hashes cannot determine semantic independence. Parent assignments require review. The supplied private pool supports one comparison. To replenish it, create genuinely new, reviewed tasks and seal the new file. Keep panels, exports, customer text and secrets out of public releases.

## Decision and interpretation

Replay must reproduce a baseline mistake that the candidate fixes. A candidate failure blocks release, and success on both sides provides insufficient evidence of repair. Regression is mandatory. A critical candidate violation or failed guard takes priority over missing measurements. Budget exhaustion, incomplete data, an invalid pair, a split violation, self-judging or fewer than eight eligible groups cannot activate a new version.

Each independent group contributes one paired outcome. W counts candidate-only successes, L counts baseline-only successes and ties are reported as both-pass and both-fail. For a complete panel the completion delta is (W − L) / N. Release requires W ≥ 2, L = 0 and a delta of at least 0.10. The gate uses integer arithmetic. Losses on a complete panel reject the change. A row lock and a comparison of both version and revision protect publication, including an intervening rollback.

These are sandbox thresholds. Shared model failure modes, synthetic disclosure policies, multiple sequential attempts, and small samples limit external validity. A pre-registered frozen holdout, independent review and memory ablations are needed to establish transfer. A live run with no reproducible failure is a valid result. Keep the baseline, prompts, rubrics, pricing and thresholds fixed for the entire run.
