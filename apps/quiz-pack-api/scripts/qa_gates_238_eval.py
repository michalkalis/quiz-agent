"""#238 — question QA gates, step 3 eval: whole-question fact-check (F1 + F3).

Runs the gate built in steps 2+3 (source-kind check + fetched source +
whole-question fact-check on the approved FACTCHECK model) over:
- the regression set (`tests/fixtures/qa_gates_238/regression_cases.json`):
  defects and holds whose gates include fact/source/confidence, plus the 2
  false-alarm controls; language-only defects belong to step 4 and are skipped;
- ~40 clean approved questions (read-only prod sample in the run dir).

Appends one JSON line per question (durable resume: done ids are skipped),
tracks spend from the reported token/search cost and stops before --cap-usd.

    uv run --no-sync python scripts/qa_gates_238_eval.py run --tag v1 [--env-file PATH]
    uv run --no-sync python scripts/qa_gates_238_eval.py report --tag v1
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from quiz_shared.paths import load_dotenv_from_ancestors

load_dotenv_from_ancestors(Path(__file__).resolve())

RUN_DIR = ROOT.parents[1] / "docs/testing/runs/qa-gates-238-eval-2026-12-02"
OUT_DIR = RUN_DIR  # results_<tag>.jsonl location; --out-dir overrides (sample stays in RUN_DIR)
FIXTURE = ROOT / "tests/fixtures/qa_gates_238/regression_cases.json"
STEP3_GATES = {"fact_check", "confidence", "source_quality"}
BARS = (0.7, 0.8, 0.9)


def _rows(path: Path) -> list[dict]:
    """Last record per id (a retried row replaces its failed attempt)."""
    last = {}
    for line in path.open():
        r = json.loads(line)
        last[r["id"]] = r
    return list(last.values())


def eval_set() -> list[dict]:
    rows = []
    for c in json.loads(FIXTURE.read_text()):
        if c["kind"] == "control" or STEP3_GATES & set(c["gates"]):
            rows.append({"id": c["question"]["id"], "kind": c["kind"], "case": c["case"],
                         "gates": c["gates"], "q": c["question"]})
    for q in json.loads((RUN_DIR / "clean_sample.json").read_text()):
        rows.append({"id": q["id"], "kind": "clean", "case": q["id"][:8], "gates": [], "q": q})
    return rows


async def _run(tag: str, cap_usd: float, limit: int | None, headroom: float,
               model: str | None = None, conc: int = 6) -> None:
    from app.verification import whole_question_check as wq
    from app.verification.fact_verifier import FactVerifier
    from app.verification.source_fetch import fetch_source
    from app.verification.source_quality import classify_source

    out = OUT_DIR / f"results_{tag}.jsonl"
    # A failed call (no claims) is retried on rerun; report keeps the last row per id.
    done = {r["id"] for r in _rows(out) if r["claims"]} if out.exists() else set()
    spent = sum(json.loads(line)["cost_cents"] for line in out.open()) / 100 if out.exists() else 0.0
    verifier = FactVerifier(model)  # None = the configured FACTCHECK model
    print(f"model={verifier._model} already spent ${spent:.2f} on {len(done)} rows", flush=True)
    sem = asyncio.Semaphore(conc)
    order = {"clean": 0, "control": 0, "defect": 1, "hold": 2}  # false-alarm rate first
    todo = sorted((r for r in eval_set() if r["id"] not in done), key=lambda r: order[r["kind"]])[:limit]

    async def one(row: dict) -> dict | None:
        nonlocal spent
        async with sem:
            if spent >= cap_usd - headroom:  # headroom for in-flight calls
                return None
            t0 = time.monotonic()
            src = await fetch_source(row["q"].get("source_url") or "")
            res = await wq.check_whole_question(row["q"], src, verifier, bar=0.0)
            spent += res.cost_cents / 100
            wall_s = round(time.monotonic() - t0, 1)
        quality = classify_source(row["q"].get("source_url") or "")
        rec = {"id": row["id"], "kind": row["kind"], "case": row["case"], "gates": row["gates"],
               "source_banned": quality.banned, "source_kind": quality.kind, "model": verifier._model, "wall_s": wall_s,
               **asdict(res)}
        with out.open("a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"{row['kind']:7} {row['case']} {res.verdict:4} conf={res.confidence:.2f} "
              f"{res.cost_cents:.1f}c total=${spent:.2f}", flush=True)
        return rec

    results = await asyncio.gather(*(one(r) for r in todo))
    if any(r is None for r in results):
        print(f"STOPPED at budget cap ${cap_usd}", flush=True)
    print(f"spent ${spent:.2f}")


def flagged(rec: dict, bar: float) -> bool:
    """Caught by the step 2+3 gate at `bar`: the recorded model labels replayed
    through the CURRENT pass rules (no API call). A pass with a proposed source
    swap is not a flag (the swap goes to the founder separately)."""
    from app.verification import whole_question_check as wq
    from app.verification.source_fetch import FetchedSource

    if rec["source_banned"]:
        return True
    if not rec["claims"]:
        return True  # could not check (unparsable / failed call): unchecked = hold
    status, _, reason = rec["source_status"].partition(":")
    data = {
        "claims": [{k: c[k] for k in ("field", "claim", "kind", "status")} for c in rec["claims"]],
        "confidence": rec["confidence"],
        "answer_correct": "correct answer is wrong" not in rec["findings"],
        "explanation_vs_excerpt": "contradicts"
        if "explanation contradicts its own source_excerpt" in rec["findings"] else "consistent",
        "replacement_source_url": rec["replacement_source_url"],
    }
    return wq.apply_rules(data, FetchedSource("", status, reason=reason), bar).verdict != wq.PASS


def report(tag: str) -> None:
    recs = _rows(OUT_DIR / f"results_{tag}.jsonl")
    cost = sum(r["cost_cents"] for r in recs)
    print(f"rows={len(recs)} spend=${cost / 100:.2f} avg={cost / len(recs):.2f}c/q")
    for bar in BARS:
        by = {k: [r for r in recs if r["kind"] == k] for k in ("defect", "hold", "control", "clean")}
        hit = {k: sum(flagged(r, bar) for r in v) for k, v in by.items()}
        neg = by["clean"] + by["control"]
        fp = hit["clean"] + hit["control"]
        tp = hit["defect"] + hit["hold"]
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec_ = tp / (len(by["defect"]) + len(by["hold"]))
        print(f"bar {bar}: defects {hit['defect']}/{len(by['defect'])} holds {hit['hold']}/{len(by['hold'])} "
              f"false alarms {fp}/{len(neg)} (clean {hit['clean']}/{len(by['clean'])}) "
              f"precision {prec:.2f} recall {rec_:.2f}")
    print("missed defects at 0.9:", [r["case"] for r in recs if r["kind"] == "defect" and not flagged(r, 0.9)])
    print("clean flagged at 0.9:", [(r["case"], r["verdict"], r["confidence"], r["findings"][:1] or r["hold_reasons"][:1])
                                    for r in recs if r["kind"] in ("clean", "control") and flagged(r, 0.9)])
    print("source replacements proposed:", sum(1 for r in recs if r["replacement_source_url"]
                                              and not r["source_status"].startswith("ok")))


def export(tag: str) -> None:
    """Write the recorded model labels of regression cases as a replay fixture,
    so the offline regression test runs real model output through real rules."""
    replay = {}  # --tag v1,v2: a later run's labels replace an earlier run's
    lines = [ln for t in tag.split(",") for ln in (RUN_DIR / f"results_{t}.jsonl").open()]
    for line in lines:
        r = json.loads(line)
        if r["kind"] in ("clean",) or not r["claims"]:
            continue
        replay[r["id"]] = {
            "source_status": r["source_status"],
            "data": {
                "claims": [{k: c[k] for k in ("field", "claim", "kind", "status", "citation")}
                           for c in r["claims"]],
                "confidence": r["confidence"],
                "answer_correct": "correct answer is wrong" not in r["findings"],
                "explanation_vs_excerpt": "contradicts"
                if "explanation contradicts its own source_excerpt" in r["findings"] else "consistent",
                "replacement_source_url": r["replacement_source_url"],
            },
        }
    path = FIXTURE.with_name("fact_check_replay.json")
    path.write_text(json.dumps({"eval_tag": tag, "cases": replay}, ensure_ascii=False, indent=1) + "\n")
    print(f"wrote {len(replay)} cases to {path}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "report", "export"])
    ap.add_argument("--tag", default="v1")
    ap.add_argument("--cap-usd", type=float, default=8.0)
    ap.add_argument("--headroom", type=float, default=0.5)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--env-file")
    ap.add_argument("--model", help="verifier model id override, e.g. session:opus (subscription, no API)")
    ap.add_argument("--concurrency", type=int, default=6)
    ap.add_argument("--out-dir", help="directory for results_<tag>.jsonl (default: the 2026-12-02 run dir)")
    a = ap.parse_args()
    if a.env_file:
        from dotenv import load_dotenv

        load_dotenv(a.env_file, override=True)
    global OUT_DIR
    if a.out_dir:
        OUT_DIR = Path(a.out_dir).resolve()
        OUT_DIR.mkdir(parents=True, exist_ok=True)
    if a.model and a.model.startswith("session:"):  # subscription run: no paid route can even be tried
        for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
            os.environ[k] = ""
    os.environ["LLM_GATEWAY"] = "direct"  # #238 eval: direct provider only, never a gateway
    if a.cmd == "run":
        asyncio.run(_run(a.tag, a.cap_usd, a.limit, a.headroom, a.model, a.concurrency))
    elif a.cmd == "export":
        export(a.tag)
    else:
        report(a.tag)


if __name__ == "__main__":
    main()
