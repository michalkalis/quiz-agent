"""Render the writer brief for one age band of the kids trial (2026-12-20).
The generator's kids prompt (`apps/quiz-pack-api/prompts/question_generation_direct_kids.md`, unchanged) with its band
section from `app.audience.band_section`, then the trial's brief.json (theme, shapes, rule) and the avoid list from
live-sk-kids.json. Same route as the 12-02 and 12-06 pilots: Opus on the subscription writes natively in Slovak with a
checked source. Usage: prompt.py <band>  -> writes writer-prompt-<band>.txt"""
import json
import re
import sys
from pathlib import Path

RUN = Path(__file__).parent
REPO = RUN.parents[3]
sys.path.insert(0, str(REPO / "apps/quiz-pack-api"))
from app.audience import band_section  # noqa: E402

band = sys.argv[1]
tpl = (REPO / "apps/quiz-pack-api/prompts/question_generation_direct_kids.md").read_text()
tpl = tpl.replace("{band_section}", band_section(band))
tpl = re.sub(r"\{[a-z_]+\}", "", tpl)  # order slots (difficulty, topics, sections) are filled below
brief = json.loads((RUN / "brief.json").read_text())
live = json.loads((RUN / "live-sk-kids.json").read_text())
parts = [tpl, "\n\n## TRIAL OVERRIDES (2026-12-20, read last, they win)\n",
 "- OUTPUT LANGUAGE: Slovak (sk). Write natively for Slovak children and parents, not a translation from English.",
 "- Sources (founder rule, overrides contract point 2): every question MUST have `source_url` and `source_excerpt`. "
 "Find the fact on the web, open the page (WebFetch) and copy the excerpt word for word from it. A fact you cannot find stated on a page is dropped.",
 "- Set `difficulty` (easy / medium / hard) by children of this band, not adults.",
]
for t in [t for t in brief["themes"] if t["age_band"] == band]:
    rows = [r for r in live if r["category"] == t["category"]]
    def ans(r):
        pa = r.get("possible_answers") or {}
        return pa.get(r["correct_answer"], r["correct_answer"]) if isinstance(pa, dict) else r["correct_answer"]
    avoid = " | ".join(f"{r['question']} -> {ans(r)}" for r in rows)
    parts += [f"\n### Topic `{t['category']}` (\"{t['topic']}\"): write exactly {t['n']} questions",
              f"Theme: {t['theme']}.", t["shapes"], "RULE: " + t["rule"],
              f"Already in the app for this topic ({len(rows)}), do NOT ask the same facts or give the same answers: {avoid}"]
parts.append("""
## OUTPUT
Write a JSON list (no prose) with one object per question:
{"pilot_id": "<short topic slug>-NN", "category": "family-...", "topic": "<topic name above>", "age_band": "%s",
 "difficulty": "easy|medium|hard", "type": "text" | "text_multichoice", "shape": "two|multi|open",
 "question": "...", "possible_answers": {"a": "...", "b": "..."} or null, "correct_answer": "<option letter for multiple choice, the short answer for open>",
 "alternative_answers": ["accepted spoken variants for open questions"], "explanation": "...",
 "source_url": "https://...", "source_excerpt": "<verbatim from the page>"}""" % band)
(RUN / f"writer-prompt-{band}.txt").write_text("\n".join(parts) + "\n")
print(band, len("\n".join(parts).split()), "words")
