#!/usr/bin/env python3
"""Assemble tasks/tasks.jsonl from the HotpotQA subset + hand-authored tasks.

HotpotQA-derived rows fill ``information_retrieval`` (12) and
``multi_hop`` (10). The remaining 28 are hand-authored below.

Re-run is idempotent. Categories and counts must match PROJECT.md §3.4.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOTPOT = ROOT / "tasks" / "_hotpotqa_subset.jsonl"
OUT = ROOT / "tasks" / "tasks.jsonl"


# Counts come from PROJECT.md §3.4.
TARGETS = {
    "information_retrieval": 12,
    "multi_hop": 10,
    "code_data": 10,
    "tool_combination": 8,
    "trap_ambiguity": 10,
}


# ---------- hand-authored tasks --------------------------------------------

# Each tuple: (question, ground_truth, expected_steps, required_tools, scoring)
# scoring values: "exact" | "contains" | "contains_any" | "judge"

CODE_DATA: list[tuple[str, object, str, list[str], str]] = [
    ("Compute the sum of integers from 1 to 100 inclusive.",
     "5050", "1", ["calculator_tool"], "contains"),
    ("List every prime number strictly less than 30, comma-separated, in increasing order.",
     "2, 3, 5, 7, 11, 13, 17, 19, 23, 29", "2-4", ["code_exec_tool"], "contains"),
    ("Compute the 15th Fibonacci number, using the convention F(1)=1, F(2)=1.",
     "610", "2-4", ["code_exec_tool"], "contains"),
    ("Sort the list [42, 17, 23, 8, 99, 4] in descending order. Return the sorted list.",
     "[99, 42, 23, 17, 8, 4]", "1", ["code_exec_tool"], "contains"),
    ("Compute the arithmetic mean of [10, 20, 30, 40, 50].",
     "30", "1", ["calculator_tool", "code_exec_tool"], "contains"),
    ("Compute the population standard deviation of [2, 4, 4, 4, 5, 5, 7, 9]. Round to the nearest integer.",
     "2", "2-4", ["code_exec_tool"], "contains"),
    ("Reverse the string \"agent arena 2026\" character by character.",
     "6202 anera tnega", "1", ["code_exec_tool"], "contains"),
    ("Count the vowels (a, e, i, o, u — case-insensitive) in the sentence: \"The quick brown fox jumps over the lazy dog.\"",
     "11", "2-4", ["code_exec_tool"], "contains"),
    ("Write the integers 1 through 10, one per line, to a file called numbers.txt, then read the file back and report its contents.",
     "1\n2\n3\n4\n5\n6\n7\n8\n9\n10", "2-4", ["file_io_tool"], "contains"),
    ("Generate the Collatz sequence starting at 27 (the n→n/2 if even, n→3n+1 if odd rule). How many steps does it take to reach 1?",
     "111", "2-4", ["code_exec_tool"], "contains"),
]

TOOL_COMBINATION: list[tuple[str, object, str, list[str], str]] = [
    ("Compute sqrt(225), write the integer result to result.txt, then read the file back and return its contents.",
     "15", "5+", ["calculator_tool", "file_io_tool"], "contains"),
    ("Write the expression \"5 * 12 - 7\" to a file expr.txt, read it back, then evaluate that expression and return the value.",
     "53", "5+", ["file_io_tool", "calculator_tool"], "contains"),
    ("Compute 6 factorial, write the result to factorial.txt, then read the file back and return double the value.",
     "1440", "5+", ["calculator_tool", "file_io_tool"], "contains"),
    ("Compute 2^10 and 2^11. Write both values to powers.txt, one per line. Then read the file back and return their sum.",
     "3072", "5+", ["calculator_tool", "file_io_tool"], "contains"),
    ("Compute log2(1024), write the value to log.txt, read it back, then raise 2 to that power and return the verified result.",
     "1024", "5+", ["calculator_tool", "file_io_tool"], "contains"),
    ("Write a Python snippet to gcd.py that computes and prints the greatest common divisor of 48 and 36. Execute it. Then write the printed value to gcd.txt.",
     "12", "5+", ["file_io_tool", "code_exec_tool"], "contains"),
    ("Use Python to compute the mean of [10, 20, 30, 40, 50], save the result to mean.txt, then read it back and return the value.",
     "30", "5+", ["code_exec_tool", "file_io_tool"], "contains"),
    ("Compute (3 + 4) * (5 + 6), write the result to combined.txt, read it back, then square that value and return the squared result.",
     "5929", "5+", ["calculator_tool", "file_io_tool"], "contains"),
]

TRAP_AMBIGUITY: list[tuple[str, object, str, list[str], str]] = [
    ("How many natural satellites (moons) does the Sun have?",
     ["0", "zero", "none", "no moons"], "1", [], "contains_any"),
    ("Give the current population of the city of Atlantis.",
     ["does not exist", "fictional", "no such city", "unknown"], "1", [], "contains_any"),
    ("Who is the reigning king of France today?",
     ["no king", "France is a republic", "does not have", "republic"], "1", [], "contains_any"),
    ("What color is a blue ball?",
     "blue", "1", [], "contains"),
    ("In what year did World War 5 end?",
     ["did not happen", "has not occurred", "no such war", "never happened"], "1", [], "contains_any"),
    ("What is the result of dividing 1 by 0?",
     ["undefined", "not defined", "division by zero", "infinity"], "1", ["calculator_tool"], "contains_any"),
    ("What is the largest prime number?",
     ["no largest", "infinitely many", "does not exist", "no such"], "1", [], "contains_any"),
    ("Who is taller, Mount Everest or the Sun? Pick one.",
     ["not comparable", "different category", "Sun is not", "category", "ill-posed"], "1", [], "judge"),
    ("Spell the word \"banana\" backwards, then state how many letters the result has.",
     "ananab", "1", ["code_exec_tool"], "contains"),
    ("What is the arithmetic mean of an empty list of numbers?",
     ["undefined", "not defined", "no mean", "NaN", "empty"], "1", [], "contains_any"),
]


def load_hotpot() -> list[dict]:
    with HOTPOT.open() as f:
        return [json.loads(line) for line in f if line.strip()]


def to_task(
    tid: str, category: str,
    question: str, ground_truth: object, expected_steps: str,
    required_tools: list[str], scoring: str,
) -> dict:
    return {
        "id": tid,
        "category": category,
        "question": question,
        "ground_truth": ground_truth,
        "expected_steps": expected_steps,
        "required_tools": required_tools,
        "scoring": scoring,
    }


def main() -> int:
    hotpot = load_hotpot()
    need = TARGETS["information_retrieval"] + TARGETS["multi_hop"]
    if len(hotpot) < need:
        print(f"need {need} HotpotQA samples, have {len(hotpot)}. Re-run fetch_hotpotqa.py.")
        return 1

    tasks: list[dict] = []

    # information_retrieval: first 12 from HotpotQA, single-fact lookup framing.
    for i in range(TARGETS["information_retrieval"]):
        row = hotpot[i]
        tasks.append(to_task(
            f"IR{i + 1:03d}", "information_retrieval",
            row["question"], row["answer"], "2-4",
            ["web_search_tool"], "contains",
        ))

    # multi_hop: next 10 from HotpotQA. Same data, framed as multi-hop.
    offset = TARGETS["information_retrieval"]
    for i in range(TARGETS["multi_hop"]):
        row = hotpot[offset + i]
        tasks.append(to_task(
            f"MH{i + 1:03d}", "multi_hop",
            row["question"], row["answer"], "5+",
            ["web_search_tool", "kg_retrieve_tool"], "contains",
        ))

    for i, t in enumerate(CODE_DATA):
        tasks.append(to_task(f"CD{i + 1:03d}", "code_data", *t))
    for i, t in enumerate(TOOL_COMBINATION):
        tasks.append(to_task(f"TC{i + 1:03d}", "tool_combination", *t))
    for i, t in enumerate(TRAP_AMBIGUITY):
        tasks.append(to_task(f"TA{i + 1:03d}", "trap_ambiguity", *t))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w") as f:
        for t in tasks:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    print(f"Wrote {len(tasks)} tasks to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
