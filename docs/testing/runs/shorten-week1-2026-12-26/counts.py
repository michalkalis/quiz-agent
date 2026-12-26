"""Read-only production counts for the text clean-up (#261, #238, #259, kids)."""
import asyncio, re, sys
import asyncpg

Q = {
 "approved by language": "select coalesce(language,'en') l, count(*) n from questions where review_status='approved' and pack_id is null group by 1 order by 1",
 "kids by status": "select coalesce(language,'en') l, review_status s, count(*) n from questions where pack_id is null and (age_band is not null or category like 'family-%') group by 1,2 order by 1,2",
 "mcq options >40 (questions)": "select id, coalesce(language,'en') l, review_status s, question, possible_answers::text o from questions q where pack_id is null and review_status='approved' and jsonb_typeof(possible_answers::jsonb)='object' and exists (select 1 from jsonb_each_text(possible_answers::jsonb) e where length(e.value)>40)",
 "translations by status": "select language l, status s, count(*) n from question_translations group by 1,2 order by 1,2",
}

async def main():
    c = await asyncpg.connect(re.sub(r"^postgresql\+\w+", "postgresql", sys.argv[1]))
    async with c.transaction(readonly=True):
        for name, sql in Q.items():
            rows = await c.fetch(sql)
            print(f"## {name}: {len(rows)} rows")
            for r in rows:
                print("  ", dict(r))
    await c.close()

asyncio.run(main())
