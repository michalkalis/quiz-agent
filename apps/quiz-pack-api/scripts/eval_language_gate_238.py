#!/usr/bin/env python3
"""#238 — question QA gates, step 4 eval: the sk/cs language gate.

Inputs are JSON files read from prod beforehand with a read-only SELECT (this
script never touches a database):

    clean.json   approved native sk/cs corpus rows (false-alarm control)
    trans.json   [{"en": parent row, "tr": approved translation row}, ...]

Runs the language gate (configured NATURALNESS model + hygiene) on the sk/cs
language cases of the regression fixture and the clean rows, and the
deterministic translation parity check on every pair (free). Prints caught /
false alarms; ``--record`` writes the model's findings per regression case to
the fixture the offline regression test replays.

    cd apps/quiz-pack-api
    LLM_GATEWAY=session LLM_SESSION_MAP=claude-opus-5-5=claude-opus-5-5 \\
        uv run --no-sync python scripts/eval_language_gate_238.py clean.json trans.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.generation import text_hygiene
from app.generation.language_gate import FAIL, LanguageGate, combine

FIXTURES = Path(__file__).parents[1] / "tests/fixtures/qa_gates_238"
BATCH = 10


async def _model(rows: list[dict]) -> list:
    gate, out = LanguageGate(), []
    for i in range(0, len(rows), BATCH):
        out += await gate.model_findings(rows[i : i + BATCH])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("clean")
    ap.add_argument("trans")
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()

    cases = json.loads((FIXTURES / "regression_cases.json").read_text())
    bad = [
        c
        for c in cases
        if "language" in c["gates"]
        and c["question"]["language"] in text_hygiene.LANGUAGES
    ]
    controls = [c["question"] for c in cases if c["kind"] == "control"]
    clean = json.loads(Path(args.clean).read_text())[:30] + controls
    found = asyncio.run(_model([c["question"] for c in bad] + clean))

    print("== language cases ==")
    recorded = {}
    for c, f in zip(bad, found[: len(bad)]):
        v = combine(c["question"], f)
        recorded[c["case"]] = f
        print(f"{c['case']} {c['kind']:6} {v.status:9} {v.findings}")
    print("== clean ==")
    alarms = unchecked = 0
    for row, f in zip(clean, found[len(bad) :]):
        v = combine(row, f)
        alarms += v.status == FAIL
        unchecked += f is None
        if v.status != "pass":
            print(f"{row['id'][:8]} {v.status} {v.findings}")
    caught = sum(combine(c["question"], f).status == FAIL for c, f in zip(bad, found))
    print(
        f"caught {caught}/{len(bad)}; false alarms {alarms}/{len(clean)}; unchecked {unchecked}"
    )

    pairs = json.loads(Path(args.trans).read_text())
    flagged = [
        (p["tr"]["id"][:8], fs)
        for p in pairs
        if (fs := text_hygiene.translation_parity_findings(p["en"], p["tr"]))
    ]
    for pid, fs in flagged:
        print(f"parity {pid} {fs}")
    print(f"parity: flagged {len(flagged)}/{len(pairs)} approved translations")
    if args.record:
        (FIXTURES / "language_model_findings.json").write_text(
            json.dumps(recorded, ensure_ascii=False, indent=1) + "\n"
        )


if __name__ == "__main__":
    main()
