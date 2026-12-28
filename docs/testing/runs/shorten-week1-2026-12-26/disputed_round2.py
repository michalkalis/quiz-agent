"""Second, hand-written try for the disputed explanations the checks held -> fix/disputed2.json. Only claims the source states."""
import glob, json
from pathlib import Path
run = Path(__file__).parent
E = {
"26591f55": "Kniha se jmenuje Sedm pilířů moudrosti. Lawrence v ní popisuje své zážitky z arabského povstání proti Osmanské říši.",
"71c1bc58": "Rorýs obecný vydrží ve vzduchu až deset měsíců bez přistání.",
"cf934c73": "Mills v roku 2005 vystúpil so 70-členným filharmonickým orchestrom z Montpellier a z koncertu vyšiel živý album.",
"7156041f": "1965 року він розширював погріб і викопав нижню щелепу мамонта. Так знайшли житла з кісток мамонтів.",
"b1ad2318": "Film se točil digitálně, pak se obraz přenesl na filmový pás a znovu naskenoval.",
"450e01e6": "Львів отримав магдебурзьке право від Казимира III 1356 року.",
"5c1f3dcc": "Radcliffe měl na zelené čočky silnou reakci, a tak má Harry ve filmech modré oči.",
"c3de804e": "Lidé věřili, že čarodějnice škodí dobytku a kravám berou mléko.",
"bb15be8e": "Název se obvykle odvozuje od hindského slova pro pět, protože se nápoj často připravoval z pěti surovin.",
"6763d96d": "NIST's guidelines say that passwords should not have to be changed periodically.",
"382d42f0": "Rachel Zegler, who plays Lucy Gray, did all of her singing live on set.",
"b1503eb1": "Kuttenberg je nemecký názov Kutnej Hory. Z tamojšieho striebra sa razili pražské groše.",
"f426729d": "Slovo writer znamená anglicky pisatel nebo spisovatel.",
"f61ee80f": "Dumbledore picks a golden-brown bean and chokes on it. It turns out to be earwax.",
"42428c0a": "Klub vydělával na alkoholu příliš málo.",
"d7912572": "Решак узяв паперову серветку зі столика в ресторані й написав на ній зобов'язання.",
"e81fd1e9": "The stunt comes from the TV show Candid Camera.",
"6172d7e0": "The alias is Heisenberg, a nod to the physicist Werner Heisenberg.",
"68441417": "Через нахил у 90 проміле коні не змогли б там працювати.",
}
b = {i["id"][:8]: i for f in glob.glob(str(run / "shard-*.json")) for i in json.load(open(f))["items"]}
fixes = []
for k, e in E.items():
    i = b[k]
    for f, v in (("question", i["rewrite"]["question"]), ("explanation", e)):
        if v != i[f]: fixes.append({"id": i["id"], "field": f, "old": i[f], "new": v})
(run / "fix/disputed2.json").write_text(json.dumps({"fixes": fixes}, ensure_ascii=False, indent=1))
print(len(E), len(fixes))
