"""#261 step 4: collect, review and merge 500 plain-rule Ukrainian questions.

Two steps, run from apps/quiz-pack-api (PYTHONPATH=.):
  python ../../docs/testing/runs/uk-plain-500-2026-12-13/merge.py prep
      t*.json (and u*.json, the top-up round) -> review/all-new.json (full rows),
      review/new.txt (one compact line per row, for the duplicate pass and the
      editors), review/known.txt (the uk corpus already generated: batches 1, 2
      and the pilot). Mechanical checks (Russian letters and words, topic policy,
      source domain, answer length, plain-stem guard, MCQ option length) land in
      review/checks.json.
  python ../../docs/testing/runs/uk-plain-500-2026-12-13/merge.py merge
      review/dups.json (same fact as a known row or inside the batch) and
      review/review-*.json (independent editors: keep / fix / drop per row)
      -> merged-uk.json, dropped.json, stats on stdout. Nothing is imported.
"""

import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

from app import uk_policy
from app.scoring import craft_guards

RUN = Path(__file__).parent
REV = RUN / "review"
RUNS = RUN.parent
KNOWN = [
    RUNS / "uk-corpus-2026-11-18" / "merged-uk.json",
    RUNS / "uk-corpus-2026-11-19" / "merged-uk.json",
    RUNS / "uk-plain-pilot-2026-12-13" / "merged-uk.json",
]
TEXT_FIELDS = ("question", "correct_answer", "explanation")


def _num(p: Path) -> tuple[str, int]:
    m = re.fullmatch(r"([tu])(\d+)\.json", p.name)
    return (m.group(1), int(m.group(2))) if m else ("", 0)


def _texts(q: dict) -> list[str]:
    out = [q.get(f) or "" for f in TEXT_FIELDS]
    out += list(q.get("alternative_answers") or [])
    out += [str(v) for v in (q.get("possible_answers") or {}).values()]
    return out


def _line(q: dict) -> str:
    opts = q.get("possible_answers")
    opts = " | ".join(f"{k}) {v}" for k, v in opts.items()) if opts else "-"
    alt = "; ".join(q.get("alternative_answers") or []) or "-"
    return (f"{q['id'][:8]} [{q['category']}/{q['difficulty']}] Q: {q['question']} || A: {q['correct_answer']}"
            f" || alt: {alt} || options: {opts} || expl: {q.get('explanation') or '-'}"
            f" || src: {q.get('source_url')} || excerpt: {(q.get('source_excerpt') or '-')[:300]}")


def checks(q: dict) -> list[str]:
    found = [
        uk_policy.russian_contamination_reason(_texts(q)),
        uk_policy.topic_policy_reason(_texts(q)),
        uk_policy.source_reason(q.get("source_url")),
        craft_guards.plain_stem_reason(q["question"]),
        craft_guards.long_answer_reason(q["correct_answer"]) if not q.get("possible_answers") else None,
        None if q.get("source_url") else "no_source_url",
    ]
    for v in (q.get("possible_answers") or {}).values():
        if len(str(v)) > 40:
            found.append(f"long_option({len(str(v))})")
    return [f for f in found if f]


def prep() -> None:
    files = sorted((p for p in RUN.glob("[tu]*.json") if _num(p)[1]), key=_num)
    rows = [q for p in files for q in json.loads(p.read_text())]
    for q in rows:  # host typo seen in the pilot and here: wikipedia.com does not serve the article
        if q.get("source_url"):
            q["source_url"] = q["source_url"].replace(".wikipedia.com/", ".wikipedia.org/")
    assert len({q["id"][:8] for q in rows}) == len(rows), "id8 collision"
    REV.mkdir(exist_ok=True)
    (REV / "all-new.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    (REV / "new.txt").write_text("\n".join(_line(q) for q in rows) + "\n")
    known = [q for p in KNOWN for q in json.loads(p.read_text())]
    (REV / "known.txt").write_text(
        "\n".join(f"Q: {q['question']} || A: {q['correct_answer']}" for q in known) + "\n")
    flagged = {q["id"][:8]: c for q in rows if (c := checks(q))}
    (REV / "checks.json").write_text(json.dumps(flagged, ensure_ascii=False, indent=1))
    print(f"{len(files)} files, {len(rows)} rows, {len(known)} known rows, {len(flagged)} flagged")
    print(Counter(q["category"] for q in rows), sum(1 for q in rows if q.get("possible_answers")), "mcq")


def stats(stems: list[str]) -> str:
    w = sorted(craft_guards.stem_word_count(s) for s in stems)
    ctx = sum(1 for s in stems if craft_guards.is_context_stem(s))
    return (f"n={len(w)} median={statistics.median(w)} p90={w[int(0.9 * len(w))]} max={max(w)} "
            f"context_form={ctx} ({100 * ctx / len(w):.0f} %)")


def merge() -> None:
    rows = json.loads((REV / "all-new.json").read_text())
    by8 = {q["id"][:8]: q for q in rows}
    keep, fixes, dropped, opened, errors = set(), {}, {}, set(), {}
    opened_by, verify_errors = {}, {}  # review-verify-*.json: the source-check pass over every unchecked row
    for p in sorted(REV.glob("review-*.json")):
        r = json.loads(p.read_text())
        keep |= set(r["keep"])
        for f in r.get("fix", []):  # later files (review-trim.json) add to earlier changes
            fixes.setdefault(f["id"], {"changes": {}})["changes"].update(f.get("changes") or {})
        for d in r.get("drop", []):
            dropped[d["id"]] = "editor: " + d["why"]
        opened |= set(r.get("opened", []))
        for id8 in r.get("opened", []):  # last pass that opened the source wins
            opened_by[id8] = p.stem
        errors.update({e["id"]: e["why"] for e in r.get("factual_errors", [])})
        if p.stem.startswith("review-verify"):
            verify_errors.update({e["id"]: e["why"] for e in r.get("factual_errors", [])})
    for d in json.loads((REV / "dups.json").read_text()):
        dropped[d["id"]] = f"duplicate ({d['kind']}): {d['why']}"
    decided = keep | set(fixes) | set(dropped)
    assert decided == set(by8), f"undecided {set(by8) - decided}, unknown {decided - set(by8)}"
    out, holds = [], {}
    for id8, q in by8.items():
        if id8 in dropped:
            continue
        for field, new in (fixes.get(id8, {}).get("changes") or {}).items():
            q[field] = new
        bad = checks(q)
        # a topic hold is a keyword hit for a human, not a drop: the editors judged
        # the topic under rule 5, and the importer holds these rows for review anyway
        if held := [b for b in bad if b.startswith(uk_policy.HOLD_PREFIX)]:
            holds[id8] = held
        bad = [b for b in bad if b not in held]
        assert not bad, (id8, bad)
        assert q["language"] == "uk", id8
        out.append(q)
    (RUN / "merged-uk.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    (RUN / "dropped.json").write_text(json.dumps(dropped, ensure_ascii=False, indent=1))
    # per kept row: was its source opened, and by which review pass (kept out of the import file)
    check = {q["id"][:8]: {"source_opened": q["id"][:8] in opened_by, "by": opened_by.get(q["id"][:8])} for q in out}
    (REV / "source-check.json").write_text(json.dumps(check, ensure_ascii=False, indent=1))
    unchecked = [k for k, v in check.items() if not v["source_opened"]]
    print(f"kept rows with source opened {len(out) - len(unchecked)}/{len(out)}; unchecked {unchecked}")
    print(f"source-check pass: factual errors {len(verify_errors)}")
    mcq = sum(1 for q in out if q.get("possible_answers"))
    print(f"produced {len(rows)}; kept {len(out)} ({len(set(fixes) - set(dropped))} fixed); dropped {len(dropped)}")
    print(f"mcq {mcq} ({100 * mcq / len(out):.0f} %); sources opened by editors {len(opened)}; "
          f"factual errors found {len(errors)}; topic-policy keyword holds kept {len(holds)}")
    print("categories", dict(Counter(q["category"] for q in out)))
    print("difficulty", dict(Counter(q["difficulty"] for q in out)))
    print("kept    ", stats([q["question"] for q in out]))
    print("produced", stats([q["question"] for q in rows]))


if __name__ == "__main__":
    {"prep": prep, "merge": merge}[sys.argv[1]]()
