"""Render the writer brief for one topic of the English kids batch (2026-12-20). Same route as the 12-20 trial
(kids-trial-2026-12-20/prompt.py): the generator's kids prompt (`prompts/question_generation_direct_kids.md`, unchanged)
with its band section from `app.audience.band_section`, then brief.json (theme, shapes, rule). Production has no English
kids questions, so the avoid list is empty; the writer keeps its own 35 apart by fact.
Usage: prompt.py <category> [n]  -> writes writer-prompt-<category>.txt"""
import json
import re
import sys
from pathlib import Path

RUN = Path(__file__).parent
REPO = RUN.parents[3]
sys.path.insert(0, str(REPO / "apps/quiz-pack-api"))
from app.audience import band_section

cat = sys.argv[1]
t = next(t for t in json.loads((RUN / "brief.json").read_text())["themes"] if t["category"] == cat)
n = int(sys.argv[2]) if len(sys.argv) > 2 else t["n"]
band = t["age_band"]
tpl = (REPO / "apps/quiz-pack-api/prompts/question_generation_direct_kids.md").read_text()
tpl = tpl.replace("{band_section}", band_section(band))
tpl = re.sub(r"\{[a-z_]+\}", "", tpl)  # order slots (difficulty, topics, sections) are filled below
live = [r for r in json.loads((RUN / "live-kids.json").read_text()) if r["language"] == "en" and r["category"] == cat]
extra = json.loads((RUN / f"avoid-{cat}.json").read_text()) if (RUN / f"avoid-{cat}.json").exists() else []
avoid = " | ".join([f"{r['question']} -> {r['correct_answer']}" for r in live] + extra) or "none yet"
parts = [tpl, "\n\n## BATCH OVERRIDES (2026-12-20, read last, they win)\n",
 "- OUTPUT LANGUAGE: English (en). Write natively for children and parents, not a translation.",
 ("- Sources (founder rule, overrides contract point 2): every question MUST have `source_url` and `source_excerpt`. "
  "Find the fact on the web, open the page (WebFetch) and copy the excerpt word for word from it. A fact you cannot find stated on a page is dropped."),
 "- Set `difficulty` (easy / medium / hard) by children of this band, not adults.",
 f"\n### Topic `{t['category']}` (\"{t['topic']}\"): write exactly {n} questions",
 f"Theme: {t['theme']}.", t["shapes"] if n == t["n"] else "Keep the shapes mix of the batch: multiple choice about 20-30 %, the rest open.",
 "RULE: " + t["rule"],
 f"No two questions may ask the same fact or have the same answer. Already in the app or written for this topic, do NOT ask the same facts or give the same answers: {avoid}",
 f"""
## OUTPUT
Write a JSON list (no prose) with one object per question:
{{"pilot_id": "<short topic slug>-NN", "category": "{cat}", "topic": "{t['topic']}", "age_band": "{band}",
 "difficulty": "easy|medium|hard", "type": "text" | "text_multichoice", "shape": "two|multi|open",
 "question": "...", "possible_answers": {{"a": "...", "b": "..."}} or null, "correct_answer": "<option letter for multiple choice, the short answer for open>",
 "alternative_answers": ["accepted spoken variants for open questions"], "explanation": "...",
 "source_url": "https://...", "source_excerpt": "<verbatim from the page>"}}"""]
(RUN / f"writer-prompt-{cat}.txt").write_text("\n".join(parts) + "\n")
print(cat, n, len("\n".join(parts).split()), "words")
