"""Wave fun10-uk, 2026-12-29: easy Ukrainian core questions. uk was left out of fun8 by mistake (the 505 prepared rows had been imported on
2026-12-13/14, see uk505_check.py). Reuses the fun8 subtopics: uk players do not get the English questions, so there are no cross-language twins.
Usage: make_themes10.py"""
from pathlib import Path
s = Path(__file__).with_name("make_themes8.py").read_text()
exec(s.split('for l in ("sk", "cs", "en"):')[0])
LEVEL += ("For Ukrainian: nothing about the war or relations with Russia, no Russian subjects, films, singers or sources; names and titles in the form Ukrainians use. ")
N = {"movies-music": 20, "sports": 18, "history": 14, "food-everyday": 12, "science-nature": 9, "geography-world": 9, "entertainment": 8}
build("fun10", "uk", N, {k: [(t, 1) for t in v] for k, v in T.items()})
