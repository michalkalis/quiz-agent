"""Runs kids_judge.py on every written cell without a verdict. Usage: judge_cells.py (resumable, 3 cells at a time)"""
import concurrent.futures as cf, json, os, subprocess, sys
from pathlib import Path
from topics import CELLS, NATIVE, UK_ONLY, cell_id
RUN = Path(__file__).parent; ROUND = os.environ.get("ROUND", "")
def one(a):
    band, cat, l = a; cid = cell_id(band, cat) + ROUND; g = RUN / "gen" / f"{cid}-{l}.json"; o = RUN / "judge" / f"{cid}-{l}.json"
    if not g.exists() or o.exists(): return
    i = RUN / "judge" / f"in-{cid}-{l}.json"
    i.write_text(json.dumps([{"id": f"{cid}-{q['n']:02d}", "question": q["question"], "options": " / ".join(q["options"]), "answer": q["correct_answer"], "explanation": q["explanation"], "band": band, "category": cat} for q in json.loads(g.read_text())], ensure_ascii=False))
    p = subprocess.run([sys.executable, str(RUN / "kids_judge.py"), f"{cid}-{l}", l, str(i)], capture_output=True, text=True); print((p.stdout or p.stderr[-300:]).strip(), flush=True); i.unlink()
with cf.ThreadPoolExecutor(3) as ex: list(ex.map(one, [(b, c, l) for b, c, *_ in CELLS + NATIVE for l in ("en", "sk", "cs", "uk")] + [(b, c, "uk") for b, c, *_ in UK_ONLY]))
