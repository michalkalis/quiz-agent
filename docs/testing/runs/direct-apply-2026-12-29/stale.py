import asyncio,asyncpg,re,sys,json
from collections import Counter
async def m():
    c=await asyncpg.connect(re.sub(r"^postgresql\+\w+","postgresql",sys.argv[1]))
    r=await c.fetch("select t.question_id::text q,t.language l,date(t.updated_at) d,q.review_status s from question_translations t join questions q on q.id=t.question_id where t.status='stale'")
    print(Counter((x['l'],str(x['d']),x['s']) for x in r))
    ours={i['id'] for i in json.load(open(sys.argv[2]+'/batch.json'))['items']}|{i['id'] for i in json.load(open(sys.argv[2]+'/parents.json'))['items']}
    print('ours',sum(x['q'] in ours for x in r)); await c.close()
asyncio.run(m())
