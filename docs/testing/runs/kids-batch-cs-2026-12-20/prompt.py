"""Render the writer brief for one topic of the Czech kids batch (2026-12-20). Copy of kids-trial-2026-12-20/prompt.py,
one writer per topic: the generator's kids prompt (`apps/quiz-pack-api/prompts/question_generation_direct_kids.md`,
unchanged) with its band section from `app.audience.band_section`, then this run's brief.json (theme, shapes, rule) and
the avoid list from live-cs-kids.json (empty for the first round; for the top-up, a fresh dump holding this batch).
Usage: prompt.py <category> [n round]  -> writer-prompt-<category>.txt or writer-prompt-<round>-<category>.txt"""
import json
import re
import sys
from pathlib import Path

RUN = Path(__file__).parent
REPO = RUN.parents[3]
sys.path.insert(0, str(REPO / "apps/quiz-pack-api"))
from app.audience import band_section

cat = sys.argv[1]
n_override = int(sys.argv[2]) if len(sys.argv) > 2 else None
rnd = sys.argv[3] if len(sys.argv) > 3 else ""
brief = json.loads((RUN / "brief.json").read_text())
t = next(t for t in brief["themes"] if t["category"] == cat)
band = t["age_band"]
tpl = (REPO / "apps/quiz-pack-api/prompts/question_generation_direct_kids.md").read_text()
tpl = tpl.replace("{band_section}", band_section(band))
tpl = re.sub(r"\{[a-z_]+\}", "", tpl)  # order slots (difficulty, topics, sections) are filled below
live = json.loads((RUN / "live-cs-kids.json").read_text())
rows = [r for r in live if r["category"] == cat]
def ans(r):
    pa = r.get("possible_answers") or {}
    return pa.get(r["correct_answer"], r["correct_answer"]) if isinstance(pa, dict) else r["correct_answer"]
avoid = " | ".join(f"{r['question']} -> {ans(r)}" for r in rows) or "(none yet)"
slug = cat.removeprefix("family-")
n = n_override or t["n"]
shapes = t["shapes"] if n_override is None else f"Any shape allowed by the band (multiple choice only if the topic still has room under about 25 %); {n} questions."
parts = [tpl, "\n\n## BATCH OVERRIDES (2026-12-20, read last, they win)\n",
 "- OUTPUT LANGUAGE: Czech (cs). Write natively for Czech children and parents, not a translation from English or Slovak. "
 "A fact used in the Slovak set may be reused when it works for Czech children, but word it freshly in Czech.",
 ("- Sources (founder rule, overrides contract point 2): every question MUST have `source_url` and `source_excerpt`. "
  "Find the fact on the web, open the page (WebFetch) and copy the excerpt word for word from it. A fact you cannot find stated on a page is dropped."),
 "- Set `difficulty` (easy / medium / hard) by children of this band, not adults.",
 "- Every question is its own fact: no two questions in your list may ask the same fact or share the same correct answer.",
 f"\n### Topic `{cat}` (\"{t['topic']}\"): write exactly {n} questions",
 f"Theme: {t['theme']}.", shapes, "RULE: " + t["rule"],
 f"Already in the app for this topic in Czech ({len(rows)}): {avoid}",
 f"""
## OUTPUT
Write a JSON list (no prose) with one object per question:
{{"pilot_id": "{slug}-cs-{rnd + '-' if rnd else ''}NN", "category": "{cat}", "topic": "{t['topic']}", "age_band": "{band}",
 "difficulty": "easy|medium|hard", "type": "text" | "text_multichoice", "shape": "two|multi|open",
 "question": "...", "possible_answers": {{"a": "...", "b": "..."}} or null, "correct_answer": "<option letter for multiple choice, the short answer for open>",
 "alternative_answers": ["accepted spoken variants for open questions"], "explanation": "...",
 "source_url": "https://...", "source_excerpt": "<verbatim from the page>"}}"""]
(RUN / f"writer-prompt-{rnd + '-' if rnd else ''}{cat}.txt").write_text("\n".join(parts) + "\n")
print(cat, len("\n".join(parts).split()), "words")
