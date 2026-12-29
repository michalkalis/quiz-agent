"""Builds the change list proposed after the critic run of 2026-12-28 (founder approves before anything is applied).
Out: critic/proposal.json (machine) and critic/navrh-uprav.md (for the founder). Usage: critic_proposal.py"""
import json
from pathlib import Path
D = Path(__file__).with_name("critic")
res = json.loads((D / "critic-2026-12-28.json").read_text())["rows"]
by = {r["id"][:8]: r for r in res}
# id: (new question or None, extra accepted answers, other change)
FIX = {
 "118b1a26": ("Which farm animal flew in a hot-air balloon with a duck and a rooster in 1783?", [], None),
 "33eab814": ("Which holiday did the deeply religious Pilgrims refuse to celebrate?", [], None),
 "379ec8c3": ("Some Prohibition bootleggers wore shoes that left which animal's footprints?", [], None),
 "b6350d4a": ("Mozart wrote piano variations on the tune of which nursery rhyme?", [], None),
 "6b579dea": ("Which common sweet can't you buy in Disneyland's shops?", ["Gum"], None),
 "be2b5034": ("What shape is painted across David Bowie's face on the cover of Aladdin Sane?", ["Lightning"], None),
 "1da510f6": ("Which South African president wore a rugby shirt to hand over the 1995 Rugby World Cup trophy?", [], None),
 "f7eb757a": ("What are there two of in the sky above Luke Skywalker's home planet?", [], None),
 "8b5aab60": ("Which machine from a shop counter can you hear at the start of Pink Floyd's song Money?", ["A till"], None),
 "c8e44a8c": (None, [], "vysvetlenie: „about 33 kilometres“ → „about 21 miles, or 33 kilometres,“"),
 "3a74445b": (None, [], "možnosť „A grocery shop“ → „A grocery store“"),
 "14eb4e0e": (None, ["Oil drums"], None),
 "cbb8a104": (None, ["Young men", "Men"], None),
 "5a64e865": (None, ["Cinnamon buns"], None),
 "3624ebb7": (None, ["Na předním skle"], "odpoveď „Na předním skle“ → „Na čelním skle“"),
 "fdc52d54": ("Přes co skákaly holky, když si to dvě kamarádky natáhly kolem kotníků?", [], None),
 "791cf1dd": (None, [], "možnosť „Svědek“ → „Hostinský“ (svedok niekde naozaj platí)"),
 "53a677db": (None, ["Zajíc"], None),
 "f6cd53d2": (None, ["Mísa", "Tác"], None),
 "2c0589ef": (None, ["studeno", "sulc"], None),
 "6aa2f17a": (None, ["vanilkový puding", "šodó"], None),
 "25dba221": (None, ["kondenzácia", "zrazená para"], None),
 "a4981f44": ("Okolo ktorého horúceho jedla chodí podľa známeho porekadla mačka?", [], None),
 "fd9ae44a": ("Čo má podľa známeho porekadla na hlave človek, ktorý sám nie je bez viny?", [], None),
 "3ab6c1da": (None, ["Amerika"], None),
 "bcd077d0": (None, [], "vysvetlenie: „mesačný krok“ → „moonwalk“"),
}
# founder, 2026-12-29: "boli aj dobre vyradene niektore otazky, ktore zneli divne alebo neboli zaujimave"; the driver's pick of those
ODD = "6c77349c 0450a58e cd134246 24cc1e2e 3eb313bf f81406ff ec94cac2 278d091b ff636d1d 37b8dfe4 f21972e6 4a3159d7 cc9b9c1e 8e3704bc".split()
pull = [by[i] for i in ODD]
assert not {r["id"][:8] for r in pull} & set(FIX)
(D / "proposal.json").write_text(json.dumps({
    "archive": [r["id"] for r in pull],
    "fix": [{"id": by[k]["id"], "question": q, "accept": a, "other": o} for k, (q, a, o) in FIX.items()]}, ensure_ascii=False, indent=1))
m = ["# Návrh úprav otázok, 29. 12.", "", f"Schválené a vykonané 29. 12., výsledok je v PROGRESS.md. Vyradiť: {len(pull)} otázok. Opraviť: {len(FIX)} otázok.", "", "## Vyradiť (dajú sa kedykoľvek vrátiť)", ""]
m += [f"- {r['question']} **{r['correct_answer']}**" for r in pull]
m += ["", "## Opraviť"]
for k, (q, a, o) in FIX.items():
    m += ["", f"- {by[k]['question']} **{by[k]['correct_answer']}**"]
    if q: m.append(f"  - nové znenie: {q}")
    if a: m.append(f"  - uznať aj: {', '.join(a)}")
    if o: m.append(f"  - {o}")
(D / "navrh-uprav.md").write_text("\n".join(m) + "\n")
print(len(pull), len(FIX))
