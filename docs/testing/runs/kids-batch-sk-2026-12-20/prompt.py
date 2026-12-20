"""Writer brief for one age band of the Slovak kids batch (2026-12-20). Same route as kids-trial-2026-12-20/prompt.py:
the generator's kids prompt (unchanged) with its band section, the trial's brief.json (theme, shapes, rule) plus the
trial feedback below, n per topic from counts.json, avoid list = every sk kids question in prod (live-sk-kids.json,
any status). Usage: prompt.py <category> [<counts file>] -> writer-prompt-<category>[-topup].txt (one writer per topic)"""
import json
import re
import sys
from pathlib import Path

RUN = Path(__file__).parent
REPO = RUN.parents[3]
sys.path.insert(0, str(REPO / "apps/quiz-pack-api"))
from app.audience import band_section

cat = sys.argv[1]
cfile = sys.argv[2] if len(sys.argv) > 2 else "counts.json"
counts = json.loads((RUN / cfile).read_text())
brief = json.loads((RUN.parent / "kids-trial-2026-12-20/brief.json").read_text())
band = next(t["age_band"] for t in brief["themes"] if t["category"] == cat)
tpl = (REPO / "apps/quiz-pack-api/prompts/question_generation_direct_kids.md").read_text()
tpl = tpl.replace("{band_section}", band_section(band))
tpl = re.sub(r"\{[a-z_]+\}", "", tpl)
live = json.loads((RUN / "live-sk-kids.json").read_text())
SHAPES = {"kids_4_6": "Shapes: at most a third two-option (yes/no or a pick of two), about a quarter with 3 or 4 options, the rest short open (1 to 2 words).",
          "kids_7_9": "Shapes: about a quarter multiple choice (3 or 4 options), the rest open with one short spoken answer.",
          "kids_10_12": "Shapes: about a quarter multiple choice (3 or 4 options), the rest open with one short spoken answer."}
parts = [tpl, "\n\n## BATCH OVERRIDES (2026-12-20, read last, they win)\n",
 "- OUTPUT LANGUAGE: Slovak (sk). Write natively for Slovak children and parents, not a translation from English.",
 ("- Sources (founder rule, overrides contract point 2): every question MUST have `source_url` and `source_excerpt`. "
  "Find the fact on the web, open the page (WebFetch) and copy the excerpt word for word from it. A fact you cannot find stated on a page is dropped."),
 "- Set `difficulty` (easy / medium / hard) by children of this band, not adults.",
 ("- Trial feedback (founder and gates, 2026-12-20): for 4 to 6 not more than a third yes/no, and nothing too obvious for a preschooler; "
  "answers and options in the correct Slovak case and form; explanation ONE short factual sentence with nothing beyond the source excerpt "
  "(no extra detail, no 'even when...' additions); multiple choice about 20 to 30 %; every question a real source_url you opened; "
  "Slovak 'ťuknúť', never 'klepnúť'. Read every Slovak sentence aloud in your head: no calques, no stiff word order, nothing a Slovak parent would not say. "
  "No two questions in your batch about the same fact."),
]
for t in [t for t in brief["themes"] if t["category"] == cat]:
    n = counts[cat]
    rows = [r for r in live if r["category"] == t["category"]]
    def ans(r):
        pa = r.get("possible_answers") or {}
        return pa.get(r["correct_answer"], r["correct_answer"]) if isinstance(pa, dict) else r["correct_answer"]
    avoid = " | ".join(f"{r['question']} -> {ans(r)}" for r in rows)
    parts += [f"\n### Topic `{t['category']}` (\"{t['topic']}\"): write exactly {n} questions",
              f"Theme: {t['theme']}.", SHAPES[band], "RULE: " + t["rule"],
              f"Already in the app for this topic ({len(rows)}), do NOT ask the same facts or give the same answers: {avoid}"]
parts.append(f"""
## OUTPUT
Write a JSON list (no prose) with one object per question:
{{"pilot_id": "<short topic slug>-NN", "category": "family-...", "topic": "<topic name above>", "age_band": "{band}",
 "difficulty": "easy|medium|hard", "type": "text" | "text_multichoice", "shape": "two|multi|open",
 "question": "...", "possible_answers": {{"a": "...", "b": "..."}} or null, "correct_answer": "<option letter for multiple choice, the short answer for open>",
 "alternative_answers": ["accepted spoken variants for open questions"], "explanation": "...",
 "source_url": "https://...", "source_excerpt": "<verbatim from the page>"}}""")
(RUN / f"writer-prompt-{cat}{'-topup' if 'topup' in cfile else ''}.txt").write_text("\n".join(parts) + "\n")
print(cat, n, len("\n".join(parts).split()), "words")
