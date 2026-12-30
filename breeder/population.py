"""English-only local Promptbreeder adaptation. One paired generation per cycle."""

import fcntl
import json
import random
import time
from pathlib import Path

from .control import BASE, EXAMPLES, inputs
from .series import (
    ACTIONS,
    ARMS,
    DATA,
    MODEL,
    SHA,
    digest,
    fingerprint,
    local,
    payload,
    request,
    split,
)

OUT = Path("reports/population-en")
SEEDS = tuple(range(1000, 11000, 1000))
SIZE = 10
GENERATIONS = 20
CHECKS = (0, 5, 10, 15, 20)
EDITOR = "Rewrite the routing instructions as concise, concrete English decision rules. Fix the observed mistakes without breaking correct decisions. State the action label for each condition. Generalize beyond example wording."
STYLES = (
    "Contrast easily confused actions.",
    "Use an ordered decision list.",
    "Describe when to ask for clarification.",
    "Separate requests for information from requests for a draft.",
    "Distinguish missing facts from explicit intent.",
)
SUFFIX = "\nReturn exactly one label from this list: " + ", ".join(ACTIONS)


def data():
    train, _ = split([json.loads(s) for s in DATA.read_text().splitlines()])
    _, panels = inputs()
    translations = json.loads(Path("private/control-en.json").read_text())
    groups = [
        [dict(id=r["id"], text=mapping[r["id"]], label=r["expected_first_action"]) for r in rows]
        for rows, mapping in (
            (train, EXAMPLES),
            (panels["pilot"], translations),
            (panels["replication"], translations),
        )
    ]
    if len({r["text"] for g in groups for r in g}) != 68 or not all(
        r["text"].isascii() for g in groups for r in g
    ):
        raise ValueError("Invalid English partition")
    return groups


def write(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2))
    tmp.replace(path)


class Cycle:
    """Independent per-generation ledger, including invalid proposals and reused outputs."""

    def __init__(self, key, folder, limits):
        folder.mkdir(exist_ok=True, parents=True)
        self.file = folder / "calls.jsonl"
        self.key = key
        self.limits = limits
        self.prior = (
            [json.loads(s) for s in self.file.read_text().splitlines()]
            if self.file.exists()
            else []
        )
        self.start = time.monotonic() - (self.prior[-1]["elapsed"] if self.prior else 0)
        self.count = 0
        self.usage = {}
        self.cache = {}

    def call(self, arm, kind, system, user, seed):
        if not (system.isascii() and user.isascii()):
            raise ValueError("English ASCII protocol violated")
        route = kind == "route"
        body = payload(system, user, kind, seed, self.limits["OUTPUT_TOKENS"])
        if not route:
            body["grammar"] = r"root ::= [ -~\n]+"
        tag = fingerprint(body)
        if route and (arm, tag) in self.cache:
            return self.cache[arm, tag]
        cost = self.usage.setdefault(arm, dict(calls=0, tokens=0, meta=0))
        if self.count < len(self.prior):
            entry = self.prior[self.count]
            if (entry["tag"], entry["arm"], entry["kind"]) != (tag, arm, kind):
                raise ValueError("Checkpoint mismatch")
        else:
            remaining = self.limits["CYCLE_SECONDS"] - (time.monotonic() - self.start)
            ctx = min(4096, self.limits["CONTEXT_TOKENS"])
            share = 1 if arm == "shared" else 2
            if (
                remaining <= 0
                or cost["calls"] >= self.limits["CYCLE_CALLS"] // share
                or cost["tokens"] + ctx > self.limits["CYCLE_TOKENS"] // share
            ):
                raise RuntimeError("Cycle limit reached")
            result = request(self.key, body, remaining)
            choice = result["choices"][0]
            entry = dict(
                arm=arm,
                kind=kind,
                tag=tag,
                seed=seed,
                usage=result["usage"],
                answer=choice["message"]["content"].strip(),
                finish=choice["finish_reason"],
                elapsed=time.monotonic() - self.start,
            )
            with self.file.open("a") as f:
                print(json.dumps(entry), file=f)
        self.count += 1
        cost["calls"] += 1
        cost["tokens"] += entry["usage"]["total_tokens"]
        if kind == "meta":
            cost["meta"] += entry["usage"]["total_tokens"]
        answer = entry["answer"]
        if route:
            if entry["finish"] != "stop" or answer not in ACTIONS:
                raise ValueError("Incomplete classification")
            self.cache[arm, tag] = answer
        elif entry["finish"] != "stop" or not answer:
            return None
        return answer

    def finish(self):
        if self.count < len(self.prior):
            raise ValueError("Unconsumed trace")
        return dict(usage=self.usage, seconds=time.monotonic() - self.start)


def score(task, rows, call, arm):
    answers = {r["id"]: call(arm, "route", task + SUFFIX, r["text"], 42) for r in rows}
    return dict(correct=sum(answers[r["id"]] == r["label"] for r in rows), answers=answers)


def member(task, editor, train, valid, call, arm):
    return dict(
        task=task,
        editor=editor,
        train=score(task, train, call, arm),
        valid=score(task, valid, call, arm),
    )


def rank(m):
    return m["valid"]["correct"], m["train"]["correct"]


def propose(parent, other, train, call, arm, seed, style, hyper, cross):
    errors = [
        (r["text"], parent["train"]["answers"][r["id"]], r["label"])
        for r in train
        if parent["train"]["answers"][r["id"]] != r["label"]
    ]
    feedback = "\nErrors [message, prediction, correct action] " + json.dumps(errors)
    editor = parent["editor"]
    if hyper:
        editor = call(
            arm,
            "meta",
            "Improve the editor instruction used to rewrite routing rules. Output one reusable editing instruction in English, at most 55 words. Do not write the routing rules themselves.",
            editor + "\n" + style + feedback,
            seed + 500,
        )
        if not editor:
            return None
    prompt = parent["task"] + feedback + "\n" + style
    if cross:
        prompt += "\nCombine useful rules from this second policy: " + other["task"]
    task = call(
        arm,
        "edit",
        editor
        + " Output only the new routing rules in English, at most 90 words. Labels: "
        + ", ".join(ACTIONS),
        prompt,
        seed,
    )
    return (task, editor) if task else None


def initialize(seed, train, valid, call):
    start = member(BASE, EDITOR, train, valid, call, "shared")
    pop = [start]
    for j in range(1, SIZE * 3 + 1):
        if len(pop) == SIZE:
            break
        pair = propose(start, start, train, call, "shared", seed + j, STYLES[j % 5], False, False)
        if pair and pair[0] not in {m["task"] for m in pop}:
            pop.append(member(*pair, train, valid, call, "shared"))
    if len(pop) != SIZE:
        raise ValueError("Incomplete initial population")
    return dict(population=pop, champion=max(pop, key=rank))


def advance(seed, g, arm, state, train, valid, call):
    rng = random.Random(seed * 100 + g)
    order = rng.sample(range(SIZE), SIZE)
    pop = state["population"]
    next_pop = []
    proposals = []
    champion = state["champion"]
    for j in range(SIZE // 2):
        a, b = order[2 * j : 2 * j + 2]
        if pop[b]["train"]["correct"] > pop[a]["train"]["correct"]:
            a, b = b, a
        winner = pop[a]
        hyper = arm == "rsi" and (g + j) % 2 == 0
        cross = (g + j) % 3 == 0
        pair = propose(
            winner,
            pop[b],
            train,
            call,
            arm,
            seed * 10000 + g * 10 + j,
            STYLES[(g + j) % 5],
            hyper,
            cross,
        )
        next_pop.append(winner)
        if not pair:
            proposals.append(dict(parent=a, other=b, hyper=hyper, cross=cross, invalid=True))
            next_pop.append(pop[b])
            continue
        child = member(*pair, train, valid, call, arm)
        next_pop.append(child)
        proposals.append(dict(parent=a, other=b, hyper=hyper, cross=cross, invalid=False))
        if rank(child) > rank(champion):
            champion = child
    return dict(population=next_pop, champion=champion, proposals=proposals)


def execute(key, limits, groups):
    train, valid, test = groups
    summary = {}
    for i, seed in enumerate(SEEDS):
        root = OUT / str(seed)
        arms = ARMS if i % 2 == 0 else ARMS[::-1]
        history = []
        for g in range(GENERATIONS + 1):
            folder = root / f"generation-{g:02}"
            target = folder / "state.json"
            if not target.exists():
                ledger = Cycle(key, folder, limits)
                if not g:
                    init = initialize(seed, train, valid, ledger.call)
                    states = {a: init for a in arms}
                else:
                    states = {
                        a: advance(seed, g, a, history[-1][a], train, valid, ledger.call)
                        for a in arms
                    }
                write(target, dict(states=states, **ledger.finish()))
            history.append(json.loads(target.read_text())["states"])
            write(OUT / "progress.json", dict(seed=seed, generation=g, stage="selection"))
            print(seed, g, "selected", flush=True)
        # No test response enters a proposal, tournament or checkpoint selection.
        summary[seed] = {}
        for g in CHECKS:
            folder = root / f"test-{g:02}"
            target = folder / "scores.json"
            if not target.exists():
                ledger = Cycle(key, folder, limits)
                scores = {
                    a: score(history[g][a]["champion"]["task"], test, ledger.call, a) for a in arms
                }
                write(target, dict(scores=scores, **ledger.finish()))
            summary[seed][g] = {
                a: x["correct"] for a, x in json.loads(target.read_text())["scores"].items()
            }
            write(OUT / "progress.json", dict(seed=seed, generation=g, stage="evaluation"))
        write(OUT / "summary.json", summary)
    write(OUT / "progress.json", dict(stage="complete", pairs=len(summary)))


def main():
    cfg = dict(
        s.split("=", 1)
        for s in Path(".env").read_text().splitlines()
        if "=" in s and not s.startswith("#")
    )
    binary, weights = [
        Path(cfg[k].strip().strip("\"'")).expanduser().resolve()
        for k in ("QWEN_SERVER", "QWEN_WEIGHTS")
    ]
    if digest(weights) != SHA:
        raise ValueError("Wrong weights")
    limits = {
        k: int(cfg[k])
        for k in ("CYCLE_CALLS", "CYCLE_SECONDS", "CYCLE_TOKENS", "OUTPUT_TOKENS", "CONTEXT_TOKENS")
    }
    groups = data()
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = dict(
        seeds=list(SEEDS),
        checkpoints=list(CHECKS),
        size=SIZE,
        generations=GENERATIONS,
        limits=limits,
        model=MODEL,
        weights=SHA,
        binary=digest(binary),
        data=fingerprint(groups),
        code={
            name: digest(Path("breeder") / name)
            for name in ("population.py", "control.py", "series.py", "__main__.py")
        },
    )
    with (OUT / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = OUT / "manifest.json"
        if path.exists() and json.loads(path.read_text()) != manifest:
            raise ValueError("Manifest mismatch")
        write(path, manifest)
        with local(binary, weights, OUT, min(4096, limits["CONTEXT_TOKENS"])) as key:
            execute(key, limits, groups)


if __name__ == "__main__":
    main()
