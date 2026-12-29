"""Independent critic of a batch of quiz questions (founder, 2026-12-29): what is good, what is bad, what to improve.

The pipeline's judges answer yes or no per question. This critic reads the finished batch the way a player hears it, knows
nothing about how it was made or that anybody approved it, and gives feedback the next batch can use. Advisory only: it
changes no question and gates nothing. It runs on the Claude subscription, with a model other than the writer and the judges.

Controls: questions already known to be weak are mixed in unmarked. If the critic does not rate them clearly lower than the
batch, its opinion is worth little; the result carries both averages so this is visible.

Input: JSON list of {id, language, category, difficulty, question, correct_answer, possible_answers, explanation}.
Output: <out>.json with every rating, the per-language summaries and the overall feedback.
Usage: critic_review.py --rows rows.json --controls weak.json --out critic [--model claude-fable-5-2]   (resumable)
"""

import argparse
import concurrent.futures as cf
import hashlib
import json
import random
import subprocess
from collections import Counter
from pathlib import Path
from statistics import mean

from quiz_shared.llm.session_cli import (
    build_command,
    ensure_subscription_login,
    subprocess_env,
)

WHO = {"en": "the USA or the UK", "sk": "Slovakia", "cs": "the Czech Republic", "uk": "Ukraine"}
LANG = {"en": "English", "sk": "Slovak", "cs": "Czech", "uk": "Ukrainian"}
PROBLEMS = ["dull", "too_obvious", "too_hard", "unclear", "several_answers", "answer_given_away", "unnatural_language",
            "wrong_fact", "cliche", "too_similar", "weak_explanation", "unpleasant", "dated"]
CHUNK, CONTROLS_PER_CHUNK, PARALLEL = 50, 5, 3

ROWS_SCHEMA = {"type": "object", "required": ["rows", "strengths", "weaknesses"], "properties": {
    "rows": {"type": "array", "items": {"type": "object", "required": ["n", "score", "problems", "note"], "properties": {
        "n": {"type": "integer"}, "score": {"type": "integer", "minimum": 1, "maximum": 5},
        "problems": {"type": "array", "items": {"enum": PROBLEMS}}, "note": {"type": "string"}}}},
    "strengths": {"type": "array", "items": {"type": "string"}},
    "weaknesses": {"type": "array", "items": {"type": "string"}}}}
SUMMARY_SCHEMA = {"type": "object", "required": ["verdict", "good", "bad", "improve"], "properties": {
    "verdict": {"type": "string"},
    **{k: {"type": "array", "items": {"type": "object", "required": ["point", "examples"], "properties": {
        "point": {"type": "string"}, "examples": {"type": "array", "items": {"type": "string"}}}}} for k in ("good", "bad", "improve")}}}


def ask(prompt: str, schema: dict, model: str) -> dict:
    cmd = build_command(model, max_turns=4, tools="", json_schema=schema)
    last = ""
    for _ in range(3):
        try:
            p = subprocess.run(cmd, check=False, input=prompt, capture_output=True, text=True, timeout=1200, env=subprocess_env())
        except subprocess.TimeoutExpired:
            last = "timeout"
            continue
        try:
            return json.loads(p.stdout)["structured_output"]
        except (json.JSONDecodeError, KeyError):
            last = (p.stderr or p.stdout)[-300:]
    raise RuntimeError(f"critic call failed 3x: {last}")


def heard(n: int, q: dict) -> str:
    options = q.get("possible_answers")
    options = list(options.values()) if isinstance(options, dict) else options
    return (f"{n}. [{q['category']}] {q['question']}" + (f" (choices: {' / '.join(options)})" if options else "")
            + f" => {q['correct_answer']} | Explanation: {q.get('explanation') or '-'}")


def make_chunks(rows: list[dict], controls: list[dict]) -> list[dict]:
    """Shuffled chunks of one language with a few controls each; the same input always gives the same chunks."""
    rng = random.Random(20261229)
    chunks = []
    for lang in sorted({q["language"] for q in rows}):
        own = sorted((q for q in rows if q["language"] == lang), key=lambda q: q["id"])
        weak = sorted((q for q in controls if q["language"] == lang), key=lambda q: q["id"])
        rng.shuffle(own)
        rng.shuffle(weak)
        for i in range(0, len(own), CHUNK):
            k = i // CHUNK * CONTROLS_PER_CHUNK
            mixed = own[i:i + CHUNK] + weak[k:k + CONTROLS_PER_CHUNK]
            rng.shuffle(mixed)
            chunks.append({"language": lang, "rows": mixed})
    return chunks


def review(chunk: dict, model: str) -> dict:
    lang = chunk["language"]
    prompt = f"""You are an independent critic of quiz questions: a sharp quiz editor and a native {LANG[lang]} speaker who has sat through many
quiz nights with ordinary adults in {WHO[lang]}. A voice app reads each question aloud once, people answer aloud, then they hear the answer and the
explanation. You do not know who wrote these questions and you owe nobody politeness. Say honestly what works and what does not.

Score every question from 1 to 5 as something said aloud at a table: 5 = people laugh, argue or tell it to somebody the next day; 4 = clearly good;
3 = fine, forgettable; 2 = weak, better left out; 1 = embarrassing or broken. Use the whole scale; most ordinary questions are a 3.
List problems only where you really see one (empty list otherwise): dull, too_obvious, too_hard, unclear (hard to grasp by ear), several_answers
(another answer is defensible; say which), answer_given_away, unnatural_language (say what a native would say), wrong_fact (say what is wrong),
cliche (everybody has heard it in other quizzes), too_similar (to another question here; give its number), weak_explanation, unpleasant, dated.
"note" is one short concrete sentence, required for scores 1, 2 and 5 and for every problem, otherwise empty.
Then "strengths" and "weaknesses" of this set as a whole: patterns, not single questions, at most 5 each, each with question numbers.

{chr(10).join(heard(n, q) for n, q in enumerate(chunk['rows'], 1))}

Every number exactly once in "rows"."""
    out = ask(prompt, ROWS_SCHEMA, model)
    rated = {r["n"]: r for r in out["rows"] if 1 <= r["n"] <= len(chunk["rows"])}
    missing = [n for n in range(1, len(chunk["rows"]) + 1) if n not in rated]
    if missing:
        raise RuntimeError(f"critic left out rows {missing} of a {lang} chunk")
    return {"language": lang, "strengths": out["strengths"], "weaknesses": out["weaknesses"],
            "rows": [{"id": q["id"], "score": rated[n]["score"], "problems": rated[n]["problems"], "note": rated[n]["note"]}
                     for n, q in enumerate(chunk["rows"], 1)]}


def summarise(rows: list[dict], reviews: list[dict], model: str, output_language: str) -> dict:
    def line(r):
        return f"- {r['language']} [{r['category']}] {r['score']}/5 {r['question']} => {r['correct_answer']} | {', '.join(r['problems']) or 'no problem'} | {r['note']}"
    noted = [r for r in rows if r["note"] or r["problems"]]
    prompt = f"""You are the chief critic of a voice quiz. Your critics read a new batch of {len(rows)} questions independently. From their notes write
feedback for the team that writes the questions. It must help them write a better next batch: patterns first, each backed by real questions quoted
from the notes, no flattery, no general advice that fits any quiz. Weigh how often a thing occurs; do not blow up a single case.
"verdict": 2 or 3 plain sentences. "good", "bad", "improve": 3 to 5 points each; "improve" says concretely what to do differently.
Write in {output_language}, plain words, no jargon; quote questions in their own language.

Average score per language: {json.dumps({lang: round(mean(r['score'] for r in rows if r['language'] == lang), 2) for lang in sorted({r['language'] for r in rows})})}
Number of questions per score: {json.dumps(Counter(str(r['score']) for r in rows))}
Problems found: {json.dumps(Counter(p for r in rows for p in r['problems']))}
Set-level remarks: {json.dumps([{k: v[k] for k in ('language', 'strengths', 'weaknesses')} for v in reviews], ensure_ascii=False)}
Notes:
{chr(10).join(map(line, noted))}"""
    return ask(prompt, SUMMARY_SCHEMA, model)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", required=True)
    ap.add_argument("--controls", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="claude-fable-5-2")
    ap.add_argument("--output-language", default="Slovak")
    a = ap.parse_args()
    rows, controls = json.loads(Path(a.rows).read_text()), json.loads(Path(a.controls).read_text())
    chunks = make_chunks(rows, controls)
    parts = Path(f"{a.out}.parts")
    parts.mkdir(parents=True, exist_ok=True)
    ensure_subscription_login()

    def one(chunk: dict) -> dict:
        key = hashlib.sha1((a.model + "".join(q["id"] for q in chunk["rows"])).encode()).hexdigest()[:12]
        path = parts / f"{chunk['language']}-{key}.json"
        if not path.exists():
            path.write_text(json.dumps(review(chunk, a.model), ensure_ascii=False, indent=1))
            print("reviewed", path.name, flush=True)
        return json.loads(path.read_text())

    with cf.ThreadPoolExecutor(PARALLEL) as ex:
        reviews = list(ex.map(one, chunks))
    by_id = {q["id"]: q for q in rows}
    rated = [{**by_id[r["id"]], **r} for v in reviews for r in v["rows"] if r["id"] in by_id]
    control_scores = [r["score"] for v in reviews for r in v["rows"] if r["id"] not in by_id]
    result = {"model": a.model, "questions": len(rated), "average": round(mean(r["score"] for r in rated), 2),
              "controls": len(control_scores), "controls_average": round(mean(control_scores), 2) if control_scores else None,
              "scores": dict(sorted(Counter(r["score"] for r in rated).items())),
              "problems": dict(Counter(p for r in rated for p in r["problems"]).most_common())}
    print(json.dumps(result), flush=True)
    result["summary"] = summarise(rated, reviews, a.model, a.output_language)
    result["rows"] = [{k: r[k] for k in ("id", "language", "category", "question", "correct_answer", "score", "problems", "note")} for r in rated]
    Path(f"{a.out}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
