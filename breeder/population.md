# English population study · local protocol

The primary endpoint is the paired difference in exact first-action accuracy on 48 synthetic English requests at generation 20. Report all ten seeds, including ties. Scores at 0, 5, 10 and 15 are secondary. The 48 messages were used for earlier static controls, so this is an exploratory reuse of a benchmark. The source data and translations stay local.

Each seed initializes a common population of ten distinct policies including the baseline. Only the 12 English training examples provide error feedback. The eight former pilot cases are now validation cases. The champion is updated strictly by validation score, then training score. At an exact tie the incumbent stays. The original single-policy experiment remains separately reproducible.

Five random binary tournaments per generation select parents by training score. Winners persist and each produces one child. Both arms use the same sampling seeds, editing styles and crossover schedule. The Fixed editor stays frozen. RSI rewrites and inherits the editor on alternating proposal slots. Both use the same Qwen weights and literal label grammar. Unfinished edits are rejected and logged. No executable code is generated. After all generations of a seed freeze, its five checkpoints run on the 48 cases with no selection feedback.

One paired generation is one local cycle, with an equal split of the call and token limits. Initialization is shared. Each evaluation checkpoint runs in its own paired cycle. The configured time ceiling applies to each cycle. Compare measured costs including meta edits, identical greedy requests are cached per arm within a cycle. Checkpoint zero denotes the initial population champion, not the raw baseline.

Run or resume with `python3 -m breeder.population` in the repository root. It requires the six private replication files, private/control-en.json, the local Qwen installation and .env. The manifest pins the inputs and code. An interrupted cycle replays existing calls, verifying request hashes. Progress and local results are under reports/population-en. Never publish the private inputs or raw traces.
