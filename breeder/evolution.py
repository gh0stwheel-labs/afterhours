"""Adapted from Dylan Banarse's Promptbreeder mutator.py and ga.py (MIT, see LICENSE)."""

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Pair:
    task: str
    mutator: str


def tournament(candidate1: tuple[Pair, int], candidate2: tuple[Pair, int]) -> tuple[Pair, int]:
    # New child first, as in upstream's hypermutation quick check (ties survive).
    return candidate1 if candidate1[1] >= candidate2[1] else candidate2


def mutate_prompt(parent: Pair, feedback: str, hyper: bool, generate: Callable[[str], str]) -> Pair:
    current_mutation_prompt = parent.mutator
    current_task_prompt = parent.task
    new_mutation_prompt = current_mutation_prompt
    if hyper:
        thinking_style = "Use the observed classification errors to improve the editing strategy."
        hypermutation_instruction = (
            f"{thinking_style}\n"
            f"Please summarize and improve the following instruction for mutating prompts. "
            f"Make it more effective or diverse for transforming other prompts.\n"
            f'Original instruction: "{current_mutation_prompt}"\n'
            f"Output only the modified instruction, without any preamble or markdown."
        )
        new_mutation_prompt = generate(hypermutation_instruction + "\n" + feedback)
    mutation_instruction = (
        f"{new_mutation_prompt}\n"  # Use the (potentially original) mutation prompt
        f"Modify the following instruction:\n"  # Removed 'based on the task'
        f'Original instruction: "{current_task_prompt}"\n'
        f"Output only the modified instruction, without any preamble or markdown."
    )
    return Pair(generate(mutation_instruction + "\n" + feedback), new_mutation_prompt)
