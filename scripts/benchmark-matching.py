"""Run the optional highlight selector on four synthetic cases, entirely over loopback.

From the repo root: cd backend && PYTHONPATH=. .venv/bin/python ../scripts/benchmark-matching.py
"""

import asyncio
import json
import re
from time import perf_counter

from app.matching.provider import Ollama

CASES = (
    (["Keep a Python verification suite", "French C1", "Docker deployment"],
     ["Implemented Python unit tests"], [0]),
    (["Assurer la traçabilité Jira", "Développer des applications IA générative", "Permis B"],
     ["Intégré Gemini API pour une application IA générative"], [1]),
    (["Automate intake and status tracking", "Train an LLM", "Perform payroll"],
     ["Implemented queueing and automate status tracking"], [0]),
    (["Valider des composants FPGA", "Programmer en C", "Maîtriser VHDL", "Rédiger un plan de test"],
     ["Programmer en C dans un projet de systèmes"], [1]),
)


def lexical_baseline(criteria, evidence):
    def tokens(value):
        return set(re.findall(r"\w{3,}", value.casefold())) - {"and", "the", "une", "des", "les", "dans", "pour"}

    evidence_terms = tokens(" ".join(evidence))
    overlap = [len(tokens(criterion) & evidence_terms) for criterion in criteria]
    best = max(overlap, default=0)
    return [index for index, score in enumerate(overlap) if score == best and score > 0]


async def main():
    provider = Ollama()
    provider.model = "qwen3:0.6b"
    if not await provider.available():
        raise SystemExit("The existing qwen3:0.6b model is unavailable at the local Ollama endpoint.")
    for index, (criteria, evidence, expected) in enumerate(CASES, 1):
        start = perf_counter()
        result = {"case": index, "expected": expected, "lexical_baseline": lexical_baseline(criteria, evidence)}
        try:
            selected = await provider.select(criteria, evidence)
            result["selected"] = sorted(criteria.index(label) for label in selected)
            result["exact"] = result["selected"] == expected
        except (ValueError, KeyError, TimeoutError) as exc:
            result["error"] = type(exc).__name__
        result["seconds"] = round(perf_counter() - start, 3)
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
