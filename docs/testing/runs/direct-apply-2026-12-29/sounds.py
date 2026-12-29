"""Direct wording for 12 sound questions, founder's go-ahead 2026-12-29: sounds.py <db url> [--execute] [id8,...]
English text changes, status stays pending_review (beta only); the sk/cs texts are replaced and go through the translation gate."""
import asyncio, sys
from sqlalchemy import text
from app.corpus.shorten_apply import openai_embedder
from app.corpus.importer import qa_text
from app.corpus.text_edit import write_question_text
from app.db.engine import build_engine
from scripts.translation_runner.verify import verify_rows
from scripts.translation_runner.workset import SOURCE_COLUMNS, row_source_hash
from app.db.models.question import QuestionRow
from sqlalchemy import select
import uuid
# id8: en, sk, cs question; optional explanations
T = {
"16c92c80": ("Which South American big cat makes this sound?", "Ktorá veľká juhoamerická mačkovitá šelma vydáva tento zvuk?", "Která velká jihoamerická kočkovitá šelma vydává tento zvuk?", "In English this call is named the saw.", "Toto volanie sa po anglicky nazýva „saw“, teda píla.", "V angličtině se tomuto volání říká „saw“, tedy pila."),
"55daa3ed": ("Which bird makes this sound?", "Ktorý vták vydáva tento zvuk?", "Který pták vydává tento zvuk?"),
"3cd382ce": ("Which big cat makes this sound?", "Ktorá mačkovitá šelma vydáva tento zvuk?", "Která kočkovitá šelma vydává tento zvuk?"),
"7da86a85": ("Which animal is singing?", "Ktoré zviera tu spieva?", "Které zvíře tady zpívá?", "The golden record on the Voyager probes carries the song of humpback whales. This clip is another recording of the same species.", "Spev veľrýb vráskavcov dlhoplutvých letí vesmírom na zlatých platniach sond Voyager. Ukážka je iná nahrávka rovnakého druhu.", "Zlatá deska sond Voyager nese zpěv keporkaků. Tato ukázka je jiná nahrávka stejného druhu."),
"f50a4846": ("What has this hen just done?", "Čo táto sliepka práve urobila?", "Co tato slepice právě udělala?"),
"233cd421": ("What did this old Nokia beep say in Morse code?", "Čo hovorilo toto pípanie starých Nokií v morzeovke?", "Co v morseovce znamenalo toto pípání starých telefonů Nokia?"),
"1612d3c3": ("What can you estimate from how fast a cricket chirps?", "Čo vieš odhadnúť podľa toho, ako rýchlo cvrček cvrliká?", "Kterou veličinu můžete odhadnout podle toho, jak rychle cvrček cvrká?"),
"31e5d132": ("Why did the tone of this train's horn drop?", "Prečo tón húkačky tohto vlaku klesol?", "Proč tón houkačky tohoto vlaku klesl?"),
"654d56ee": ("What did Grieg say this piece of his reeks of?", "Čo podľa Griega cítiť z tejto jeho skladby?", "Čím podle Griega páchne tato jeho skladba?"),
"ea73f709": ("What does the musician never do while playing this instrument?", "Čo hudobník pri hraní na tomto nástroji nikdy nerobí?", "Co hudebník při hře na tento nástroj nikdy nedělá?"),
"54fc4d05": ("Which 26 things do English speaking children learn to this tune?", "Ktorých 26 vecí sa anglicky hovoriace deti učia na túto melódiu?", "Kterých 26 věcí se anglicky mluvící děti učí na tuto melodii?", "The alphabet song and Twinkle, Twinkle, Little Star share one old French tune. Mozart wrote variations on it.", "Pesnička o abecede a Twinkle, Twinkle, Little Star majú rovnakú melódiu, starú francúzsku pesničku. Mozart na ňu napísal variácie.", "Písnička o abecedě a Twinkle, Twinkle, Little Star mají společnou jednu starou francouzskou melodii. Mozart na ni napsal variace."),
"45789377": ("Which instrument does the orchestra tune to before a concert?", "Ktorý nástroj dáva orchestru tón na ladenie pred koncertom?", "Který nástroj udává orchestru tón k ladění před koncertem?"),
}
only = next((a.split(",") for a in sys.argv[2:] if not a.startswith("-")), list(T))
async def main():
    e = build_engine(sys.argv[1]); run = "--execute" in sys.argv; ids = []
    async with e.connect() as c:
        rows = {str(r.id)[:8]: r for r in (await c.execute(select(QuestionRow.__table__).where(QuestionRow.type == "audio"))).all()}
    assert not (miss := [k for k in only if k not in rows]), miss
    embed = openai_embedder() if run else None
    for k in only:
        r, t = rows[k], T[k]; ids.append(str(r.id)); assert r.review_status == "pending_review", k
        print(k, "|", r.question, "->", t[0])
        if not run: continue
        v, qv = embed([t[0], qa_text(t[0], r.correct_answer, r.possible_answers)])
        async with e.begin() as c:
            f = {"question": t[0], **({"explanation": t[3]} if len(t) > 3 else {})}
            res = await write_question_text(c, r.id, reason="direct_wording", actor="claude-thread-2026-12-29", text_fields=f, other_fields={"embedding": v, "embedding_qa": qv})
            assert res.status_after == "pending_review"
            src = dict((await c.execute(select(*(getattr(QuestionRow, n) for n in SOURCE_COLUMNS)).where(QuestionRow.id == r.id))).mappings().one())
            for n, lang in ((1, "sk"), (2, "cs")):
                sets = "question=:q, status='pending', source_hash=:h, updated_at=now()" + (", explanation=:x" if len(t) > 3 else "")
                p = {"q": t[n], "h": row_source_hash(src), "i": uuid.UUID(str(r.id)), "l": lang, **({"x": t[n + 3]} if len(t) > 3 else {})}
                assert (await c.execute(text(f"update question_translations set {sets} where question_id=:i and language=:l"), p)).rowcount == 1
                await c.execute(text("update questions set approved_languages=array_remove(approved_languages,:l) where id=:i"), {"l": lang, "i": p["i"]})
    if run:
        for lang in ("sk", "cs"): print(lang, dict(await verify_rows(e, lang, limit=len(ids), question_ids=ids)))
    async with e.connect() as c:
        for r in (await c.execute(text("select q.id,q.review_status,q.question,t.language,t.status,t.question tq,t.verification v from questions q join question_translations t on t.question_id=q.id where q.id=any(:i)"), {"i": [uuid.UUID(i) for i in ids]})).all():
            if run: print(str(r.id)[:8], r.review_status, r.language, r.status, "|", r.tq, "" if r.status == "approved" else str(r.v)[:700])
    await e.dispose()
asyncio.run(main())
