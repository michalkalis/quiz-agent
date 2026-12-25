"""brief.json for the English kids batch: the 12-20 trial brief (founder-approved quality) carried over to English.
Changes only what the language and the batch size need: English output and spelling, English Harry Potter names,
35 per topic, the shapes mix of the batch brief, and the trial feedback for 4-6 (at most a third yes/no, nothing too
obvious for a preschooler)."""
import json
from pathlib import Path

RUN = Path(__file__).parent
trial = json.loads((RUN.parent / "kids-trial-2026-12-20/brief.json").read_text())
SK = ("Slovak: the correct answer and every option must be in the case and form that completes the question naturally "
      "when read aloud (question 'Z ktorého zvieraťa...?' -> options 'Z prasaťa', 'Z kravy'; question 'Čím sa živil...?' "
      "-> 'Rastlinami'); check every option against the question once more before you finish.")
EN = ("English: write natively for children and parents in the UK and the US alike (the app is sold in en-GB and en-US): "
      "prefer words that are the same on both sides (no mum/mom, no candy/sweets, no fall/autumn, no soccer/football "
      "where another word works); where a spelling must differ, use British spelling as the existing English corpus does "
      "(colour, favourite, grey). Every option must answer the question naturally when read aloud; check every option "
      "against the question once more before you finish.")
FEEDBACK_46 = (" Trial feedback for 4 to 6: not more than a third of the questions may be yes/no, and drop any question "
               "that is too obvious even for a preschooler (the answer is given away by the question or every child "
               "already says it without thinking).")
SOURCES = ("never fan wikis alone except the official Minecraft Wiki for game facts)",
           "never fan wikis or fan sites when an authoritative page exists, except the official Minecraft Wiki for game facts)")
SHAPES = {
    "kids_4_6": "Shapes for 35: 8 two-option (yes/no or a pick of two), 8 with 3 options, 19 short open (1 to 2 words).",
    "kids_7_9": "Shapes for 35: 9 multiple choice (3 or 4 options), 26 open with one short spoken answer.",
    "kids_10_12": "Shapes for 35: 9 multiple choice (3 or 4 options), 26 open with one short spoken answer.",
}
TOPICS = {"family-dinosaurs": "Dinosaurs", "family-gross-but-true": "Gross but true", "family-lego": "LEGO",
          "family-minecraft": "Minecraft", "family-harry-potter": "Harry Potter", "family-spies-and-codes": "Spies and codes"}
themes = []
for t in trial["themes"]:
    rule = t["rule"].replace(SK, EN).replace(*SOURCES)
    assert EN in rule and SOURCES[1] in rule, t["category"]
    if t["age_band"] == "kids_4_6":
        rule += FEEDBACK_46
    if t["category"] == "family-minecraft":
        rule = rule.replace("Mob and item names as Slovak children say them (often the English name: creeper, Enderman).",
                            "Mob and item names exactly as the game spells them in English (creeper, Enderman).")
    if t["category"] == "family-harry-potter":
        rule = rule.replace(rule[rule.index("Harry Potter: names as in the Slovak"):rule.index("NO SPOILERS")],
                            "Harry Potter: names exactly as in the original English books (Hogwarts, Quidditch, "
                            "Gryffindor, Ravenclaw, Hufflepuff, Slytherin, Hedwig). ")
        assert "Slovak" not in rule
    theme = t["theme"].replace("Rokfort", "Hogwarts").replace("metlobal", "Quidditch")
    themes.append({**t, "topic": TOPICS[t["category"]], "theme": theme, "n": 35, "shapes": SHAPES[t["age_band"]], "rule": rule})
out = {"note": "English kids batch 2026-12-20 (#236 — family section). The trial's founder-approved rule (kids-trial-2026-12-20/brief.json) in English; generator code and prompts unchanged.",
       "language": "en", "native": True, "themes": themes}
(RUN / "brief.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
print([ (t["category"], len(t["rule"].split())) for t in themes])
