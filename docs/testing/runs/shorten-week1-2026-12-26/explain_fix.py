"""Fixes for the 106 disputed questions -> fix/disputed.json. Explanations: the importer's ExplanationRepairer
(removes the disputed claims, subscription); pulled questions: hand-written below."""
import asyncio, glob, json
from pathlib import Path
from app.corpus.explanation_repair import ExplanationRepairer
run = Path(__file__).parent
PULLED = {
"825504cd": ("Ve které zemi natáčeli hrady smyšlené Sokovie z filmu Avengers: Age of Ultron?", "Hrady a horské vesnice natáčeli v údolí Aosta na severu Itálie.", "V Itálii"),
"939f08b1": ("A shape-shifting Batman villain got his own film in 2026. What is his body made of?", "The villain is Clayface.", None),
"f36eea30": ("Koľko rokov po druhej časti Drozdajky prišiel do kín ďalší film zo sveta Hier o život?", "Od novembra 2015 do novembra 2023 ubehlo presne osem rokov.", None),
"5596fa9d": ("Který komik přezdívaný „král komiků“ hraje rádce Atakdále v pohádce Byl jednou jeden král?", "Krále hraje Jan Werich a jeho rádce Vlasta Burian.", None),
"585289e2": ("In the 1970s, where did skaters first learn aerials without holding the board?", "The move was learned in bowls and pools. Rodney Mullen later took it to flat ground.", None),
"e4e914c0": ("Ktoré zviera autora hudby C418 počuť v zvukoch ghastov v Minecrafte?", "Zvuky ghastov pochádzajú od mačky, ktorú niečo vyrušilo zo spánku.", "mačka"),
"a256df90": ("Co podle historky Daft Punk vybuchlo ve studiu, než se z nich stali roboti?", "Podle jejich verze jim sampler explodoval 9. září 1999.", None),
"170fb736": ("Kto v Londýne pokrikoval na Jonasa Hanwaya, lebo nosil dáždnik?", "Hanway bol jeden z prvých mužov v Londýne, ktorí bežne nosili dáždnik. Kočiši drožiek naňho hulákali.", None),
"4ea5ff0a": ("Které italské město získalo v roce 1087 ostatky svatého Mikuláše?", "Námořníci z Bari odvezli ostatky z Myry a do města dorazily 9. května 1087.", None),
"962c45a0": ("Ktorý maskovaný zločinec z francúzskych filmov sa zjaví aj v seriáli Arabela?", "V Arabele Fantomas pomôže dať všetko do poriadku.", None),
"3c1a274a": ("In the US Navy, which rank wears three stripes, one fewer than a captain?", "A navy captain wears four stripes. Cap'n Crunch was drawn with three, so fans joked that he was only a commander.", None),
"a059cd83": ("Ktorú slávnu paródiu na horory spolupísali autori paródie The Starving Games?", "Jason Friedberg a Aaron Seltzer patrili medzi scenáristov filmu Scary Movie.", None),
"63e33a6f": ("Proč hrdinku filmu podle románu Vyhnání Gerty Schnirch hrají dvě herečky?", "Mladší Gertu hraje Barbora Váchová a starší Milena Steinmasslová.", None),
"8b02b457": ("What is the most the pitch slider on a classic Technics SL-1200 can change the speed?", "The slider goes from minus 8 to plus 8 percent, so DJs can match the beats of two songs.", None),
"86006328": ("Který herec je synem Davida Prachaře a vnukem Ilji Prachaře?", "Herectví se v rodině Prachařů dědí už tři generace.", None),
"94144350": ("In which comedy does a boy make a wish and wake up as Tom Hanks?", "The boy wishes to be big, and he wakes up in the body of an adult.", None),
}
async def main():
    b = {i["id"]: i for f in glob.glob(str(run / "shard-*.json")) for i in json.load(open(f))["items"]}
    fixes, rows, rep, sem, none = [], [], ExplanationRepairer(), asyncio.Semaphore(6), []
    print("model", rep.model)
    async def one(x):
        i = b[x["id"]]; new = {"question": i["rewrite"]["question"]}
        if x["in_question_or_answer"]:
            p = PULLED.get(x["id"][:8])
            if not p: return
            new = {"question": p[0], "explanation": p[1]}
            if p[2]:
                new["correct_answer"] = p[2]; new["alternative_answers"] = [i["correct_answer"], *i["alternative_answers"]]
        else:
            async with sem:
                e = await rep.rewrite({"question": new["question"], "correct_answer": i["correct_answer"], "language": i["lang"], "explanation": i["rewrite"]["explanation"]}, x["findings"])
            if not e: none.append(x["id"][:8]); return
            new["explanation"] = e
        fixes.extend({"id": x["id"], "field": k, "old": i[k], "new": v} for k, v in new.items() if v != i[k])
        rows.append({**{k: i[k] for k in ("id", "lang", "question", "possible_answers", "correct_answer", "explanation", "headline_answer")}, **new})
    await asyncio.gather(*(one(x) for x in json.loads((run / "not-written.json").read_text()) if x["why"] == "gates_v2=factcheck_fail"))
    (run / "fix/disputed.json").write_text(json.dumps({"fixes": fixes}, ensure_ascii=False, indent=1))
    (run / "fix/disputed-rows.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    print("rows", len(rows), "no usable explanation", none)
asyncio.run(main())
