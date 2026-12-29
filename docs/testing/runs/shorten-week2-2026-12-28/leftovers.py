"""Batch-1 leftovers: read the rows, put the draft texts on them, run the real gates (subscription) and print the findings. No write.
leftovers.py <db url> [id8,...]  -> fix/leftovers.json"""
import asyncio, json, sys
from pathlib import Path
from app.corpus.factcheck_budget import FactCheckBudget
from app.corpus.qa_gates import QaGates
from app.corpus.shorten_apply import _load_question_rows
from app.corpus.reviewed_fixes import row_to_question
from app.db.engine import build_engine
run = Path(__file__).parent
D = {
"825504cd-": {"question": "Ve které zemi leží údolí Aosta, kde se natáčela smyšlená Sokovie z filmu Avengers: Age of Ultron?", "explanation": "Údolí Aosta leží na severozápadě Itálie."},
"26591f55-": {"question": "Kolik pilířů moudrosti má v názvu kniha vzpomínek T. E. Lawrence?", "explanation": "Lawrence v knize popisuje své zážitky z arabského povstání proti Osmanské říši."},
"585289e2-": {"question": "Before the ollie moved to flat ground, where did skaters in the 1970s do it?", "correct_answer": "In pools and bowls", "explanation": "Skaters first learned the no-handed aerial in bowls and pools."},
"e4e914c0-": {"question": "Ktoré zviera počuť v zvukoch ghastov v Minecrafte?", "correct_answer": "mačka", "explanation": "Zvuky ghastov vydala mačka autora hudby C418, keď ju niečo vyrušilo zo spánku."},
"6763d96d-": {"question": "What does the US agency NIST say companies should no longer make people change regularly?", "correct_answer": "Their passwords", "explanation": "NIST's guidelines say people should not have to change their passwords periodically."},
"382d42f0-": {"question": "How did Rachel Zegler perform her songs while filming The Ballad of Songbirds and Snakes?", "explanation": "All of her singing as Lucy Gray was done live on set."},
"d7912572-": {"question": "На чому директор «Барселони» Карлес Решак написав угоду про перехід 13-річного Мессі?", "explanation": "Решак узяв паперову серветку й написав на ній зобов'язання."},
"e81fd1e9-": {"question": "In a 1960s hidden-camera prank, actors in a lift all faced the back wall. What did a newcomer usually do?", "explanation": "The prank was on the TV show Candid Camera."},
"b1ad2318-": {"question": "Na co nechal kameraman první Duny přenést digitální záběry, než je znovu naskenoval?", "correct_answer": "na filmový pás", "alternative_answers": ["filmový pás", "na film", "film", "na filmový materiál"], "explanation": "Film se natáčel digitálně a cesta přes filmový pás dodala obrazu hloubku."},
"86006328-": {"question": "Který český herec je otcem herce Jakuba Prachaře?", "correct_answer": "David Prachař", "alternative_answers": ["David"], "explanation": "Jakub Prachař se narodil v Praze do herecké rodiny. Hercem byl i jeho dědeček Ilja Prachař."},
"35ae6287-": {"question": "What did dancers in the Haçienda's rave years drink instead of beer?", "explanation": "The Manchester club made too little money from selling alcohol."},
"4e2d9a9c-": {"question": "S kým chtělo mluvit dítě, které v roce 1955 zavolalo na americké velitelství protivzdušné obrany?", "correct_answer": "se Santa Clausem", "alternative_answers": ["Santa Claus", "se Santou", "Santa"], "explanation": "Z toho vznikla tradice, při které armáda každé Vánoce „sleduje“ Santův let."},
"6c0a1ff4-": {"question": "Kdo podle české pranostiky „noci upije a dne nepřidá“?", "correct_answer": "Lucie", "alternative_answers": ["svatá Lucie"], "explanation": "Svátek svaté Lucie připadá na 13. prosince."},
"b57ef4d2-": {"question": "Která pozdější světová hvězda vystoupila v roce 1984 v manchesterském klubu Haçienda?", "explanation": "Madonna tam 27. ledna 1984 vystoupila pro televizní pořad The Tube."},
"b4b12343-": {"question": "Which Christmas song did 'Choosin' Texas' overtake for most weeks at number one in the US?", "correct_answer": "All I Want for Christmas Is You", "alternative_answers": ["All I Want for Christmas", "Mariah Carey's All I Want for Christmas Is You"], "explanation": "Ella Langley sings 'Choosin' Texas', and Mariah Carey sings the Christmas song."},
}
async def main():
    e = build_engine(sys.argv[1]); only = sys.argv[2].split(",") if len(sys.argv) > 2 else None
    ids = json.loads((run / "fix/leftover-ids.json").read_text())
    rows = await _load_question_rows(e, [i for i in ids if i[:9] in D and (not only or i[:8] in only)])
    gates = QaGates(FactCheckBudget(e), subscription_factcheck=True, paid_sample=0)
    async def one(i, row):
        q = row_to_question(row); new = D[i[:9]]; old = {k: getattr(row, k) for k in new}
        for k, v in new.items(): setattr(q, k, v)
        o = (await gates.check([q]))[q.id]
        return {"id": i, "new": new, "old": old, "reason": o.short_reason, "record": o.record}
    out = await asyncio.gather(*(one(str(i), r) for i, r in rows.items()))
    (run / "fix/leftovers.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    for r in out:
        c = r["record"] or {}; f = c.get("fact_check") or {}
        print("\n", r["id"][:8], r["reason"], f.get("confidence"), f.get("findings"), f.get("hold_reasons"), json.dumps(c.get("language"), ensure_ascii=False)[:500])
    await e.dispose()
asyncio.run(main())
