"""Read-only: the texts that need a wording fix, with the gate findings, to fix/items.json."""
import asyncio, json, re, sys
from collections import Counter
from pathlib import Path
import asyncpg
run = Path(__file__).parent
F = "id::text, coalesce(language,'en') lang, category, age_band, type, review_status, question, possible_answers, correct_answer, alternative_answers, headline_answer, explanation, source_url, source_excerpt, reviewed_by, approval_revoked, provenance->'extra'->'gates_v2' gates, provenance->'extra'->'pending_reasons' pending_reasons"
async def main():
    c = await asyncpg.connect(re.sub(r"^postgresql\+\w+", "postgresql", sys.argv[1]))
    for t in ("json", "jsonb"):
        await c.set_type_codec(t, encoder=json.dumps, decoder=json.loads, schema="pg_catalog")
    lang_ids = []
    for l in ("sk", "cs"):
        for line in open(run.parent / f"repair-pulled-238-2026-12-22/work-{l}.jsonl"):
            r = json.loads(line)
            if r.get("reason") == "gates_v2=language_fail": lang_ids.append(r["id"])
    async with c.transaction(readonly=True):
        out = {}
        out["language"] = await c.fetch(f"select {F} from questions where id = any($1::uuid[])", lang_ids)
        out["options"] = await c.fetch(f"select {F} from questions where pack_id is null and review_status='approved' and jsonb_typeof(possible_answers::jsonb)='object' and exists (select 1 from jsonb_each_text(possible_answers::jsonb) e where length(e.value)>40)")
        out["kids"] = await c.fetch(f"select {F} from questions where pack_id is null and review_status='pending_review' and (age_band is not null or category like 'family-%') and language in ('sk','cs','en')")
    await c.close()
    out = {k: [dict(r) for r in v] for k, v in out.items()}
    (run / "fix").mkdir(exist_ok=True)
    (run / "fix/items.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    for k, v in out.items(): print(k, len(v), Counter((r["lang"], r["review_status"]) for r in v))
    print(json.dumps(out["kids"][:2], ensure_ascii=False)[:3500])
    print(Counter(str(r["pending_reasons"])[:90] for r in out["kids"]).most_common(25))
asyncio.run(main())
