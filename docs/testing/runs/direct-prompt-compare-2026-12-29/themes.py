"""Themes of the blind comparison: the 16 of model-compare-2026-12-22 for adults plus two per children's band."""
import json, os
RUN = os.path.dirname(os.path.abspath(__file__))
old = json.load(open(RUN + "/../model-compare-2026-12-22/themes.json"))["themes"]
out = {"sk": [dict(t, n=4) for t in old], "en": [dict(t, n=4) for t in old[1::2]], "kids": []}
KIDS = [("kids_4_6", "Zvieratá doma, na dvore a v zoo"), ("kids_4_6", "Jedlo a veci, ktoré máme doma"),
        ("kids_7_9", "Zvieratá a príroda"), ("kids_7_9", "Rozprávky a filmy pre deti"),
        ("kids_10_12", "Vesmír a Zem"), ("kids_10_12", "Šport a vynálezy okolo nás")]
out["kids"] = [{"category": None, "theme": t, "n": 4, "audience": a} for a, t in KIDS]
json.dump(out, open(RUN + "/themes.json", "w"), ensure_ascii=False, indent=1)
