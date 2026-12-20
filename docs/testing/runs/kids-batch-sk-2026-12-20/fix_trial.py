"""Trial questions (kids-trial-2026-12-20/questions.json) -> trial-import.json for the production import.
Drops the three the founder judged weaker, fixes the wording the trial gates named in the four held rows and moves
hp-06 to an authoritative source (Wikipedia, Hogwarts infobox: motto + translation; open.edu answered 403)."""
import json
from pathlib import Path

RUN = Path(__file__).parent
rows = json.loads((RUN.parent / "kids-trial-2026-12-20/questions.json").read_text())
DROP = {"spy-04", "hp-03", "dino-05"}  # hollow coin / metlobal sport / T. rex on two legs (founder 2026-12-20)
FIX = {
    "gross-06": {"question": "Čím si mucha zmäkčí tvrdé jedlo, aby ho mohla vysať?"},  # was „kým ho vysaje“
    "lego-02": {"explanation": "Zohriaty plast je mäkký ako cesto a v továrni ho vstreknú do foriem na kocky."},
    "spy-02": {"explanation": "Tri bodky sú v Morseovej abecede písmeno S a tri čiarky písmeno O, a tak sa signál ľahko zapamätá ako SOS."},
    "mc-02": {"explanation": "Keď v jukeboxe blízko papagájov hrá hudobný disk, papagáje začnú tancovať."},
    "hp-06": {"question": "Rokfort má latinské heslo. Čo ti radí nikdy nerobiť spiacemu drakovi?",
              "explanation": "Heslo Rokfortu Draco dormiens nunquam titillandus znamená: nikdy nešteklí spiaceho draka.",
              "source_url": "https://en.wikipedia.org/wiki/Hogwarts",
              "source_excerpt": "Never tickle a sleeping dragon."},
}
out = []
for r in rows:
    pid = r["generation_metadata"]["extra"]["pilot_id"]
    if pid in DROP:
        continue
    r.update(FIX.get(pid, {}))
    r["tags"] = r["tags"] + ["kids-batch-sk-2026-12-20"]
    out.append(r)
assert len(out) == 33, len(out)
(RUN / "trial-import.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
print(len(out), "rows")
