# Dizajn, ktorý nepôsobí ako z AI: rešerš a návrhy pre Trubbo

**Dátum:** 2026-12-02 | **Session:** rešerš dizajnu a nástrojov proti „AI vzhľadu“ | **Otázka:** aké skilly, pluginy a návody dnes existujú, čo je moderné na webe, v promo a v iOS, a čo z toho použiť pre Trubbo bez prerábania súčasných dizajnov.

## Zhrnutie

- **Trubbo web už dnes nevyzerá ako z AI.** Má tri vlastné písma, ploché farby bez prechodov, vlastného maskota a nesymetrický úvod s balíčkom kariet. Typické znaky (fialový prechod, Inter, emoji namiesto ikon, sklenené plochy) tam nie sú.
- **Riziko je inde:** v nových veciach, ktoré agent vyrobí bez písaných vizuálnych pravidiel (vedľajšie stránky webu, nové promo šablóny, nové obrazovky). Pre texty pravidlá máš, pre vzhľad nie.
- **Najväčší prínos má vlastný súbor vizuálnych pravidiel Trubbo**, nie cudzí skill. Cudzie skilly ťahajú k ich vkusu; tvoj už existuje, len je roztrúsený v rozhodnutiach.
- **Z hotových nástrojov sa oplatia tri:** oficiálny frontend-design od Anthropic (web), Impeccable (kontrolný zoznam a audit, čiastočne aj iOS) a slučka „vykresli, pozri sa, oprav“ cez prehliadač, ktorý už máš.
- **Smer na rok 2027 je „ukáž ruku“:** viditeľná ručná práca, kresba, tlačový vzhľad. Tvoje dvojfarebné ilustrácie z 12-01 do toho sedia presne. Prieskumy zároveň ukazujú, že obsah pôsobiaci ako z AI znižuje dôveru k značke.

## Čo ľudia vnímajú ako „AI vzhľad“

Najkonkrétnejšie zoznamy majú Anthropic a Impeccable. Zhodujú sa na týchto znakoch:

| Oblasť | Znaky | Trubbo dnes |
|---|---|---|
| Písmo | Inter, Roboto alebo systémové písmo na všetko, plochá hierarchia, text s farebným prechodom | <span class="badge ok">v poriadku</span> na hlavnej stránke, <span class="badge warn">systémové písmo</span> na stránkach hry, pozvánky a 404 |
| Farba | fialový prechod na bielom, fialová s tyrkysovou na tmavom, žiariace akcenty, automatická krémová | <span class="badge ok">v poriadku</span> na webe, <span class="badge warn">jeden prechod</span> na zdieľanej karte v appke, <span class="badge warn">žiariace kruhy</span> v ukážkovom videu appky |
| Rozloženie | rovnaké karty „ikona, nadpis, text“ v mriežke, vycentrovaný úvod s veľkým číslom, jednotvárne medzery | <span class="badge warn">mriežka krokov</span> v časti „ako to funguje“ |
| Tvary | sklenené plochy všade, extrémne zaoblenie, karty v kartách, hrubé zástupné ilustrácie | <span class="badge ok">v poriadku</span>, zaoblenie je vedomá súčasť štýlu |
| Pohyb | odskakovanie, pulzujúce bodky, samobežné pásy s logami | neoverené na webe |
| Text | veľa pomlčiek, „svetová špička“, slogany „nie X, ale Y“ | rieši existujúci štýl textov |

Zdroje: [Anthropic: návod na vzhľad frontendov](https://platform.claude.com/cookbook/coding-prompting-for-frontend-aesthetics), [Impeccable: katalóg znakov](https://impeccable.style/slop). Príčina podľa Anthropic: model bez usmernenia siaha po najčastejších voľbách z tréningu.

## Nástroje a návody

| Nástroj | Čo robí | Hodí sa na | Odporúčanie |
|---|---|---|---|
| [frontend-design](https://claude.com/marketplace/plugins/frontend-design) (Anthropic, zadarmo) | Vedie agenta, aby si pred kódom vybral jasný vizuálny smer a vyhol sa predvoleným voľbám | web, čiastočne promo | <span class="badge ok">áno</span> |
| [Impeccable](https://impeccable.style) (Paul Bakaus, zadarmo) | Nadstavba nad predošlým: príkazy na kritiku a doladenie, kontrola 62 znakov bez AI, režim pre iOS podľa Apple zásad | web naplno, iOS čiastočne | <span class="badge ok">vyskúšať</span> ako jednorazový audit |
| Slučka so snímkami cez prehliadač | Agent stránku vykreslí na telefóne aj na počítači, vypíše rozdiely oproti zámeru, opraví len tie, najviac 3 až 4 kolá | web, snímky z promo | <span class="badge ok">áno</span>, už nainštalované |
| [Skilly Emila Kowalského](https://github.com/emilkowalski/skills) (zadarmo) | Prísne pravidlá pre animácie a detaily ovládania | web, pravidlá prenosné na videá a appku | <span class="badge info">neskôr</span>, keď sa bude riešiť pohyb |
| [SwiftUI skill](https://github.com/AvdLee/SwiftUI-Agent-Skill) (Antoine van der Lee, zadarmo) | Správne použitie SwiftUI a Liquid Glass; kvalita kódu, nie vkus | iOS | <span class="badge info">voliteľné</span> |
| [Claude Design](https://www.anthropic.com/news/claude-design-anthropic-labs) (v predplatnom) | Návrhy a prototypy z dizajnového systému; katalóg Trubbo tam už máš | skúmanie promo a webu | <span class="badge info">už používaš</span> |
| [Taste Skill](https://github.com/Leonxlnx/taste-skill), [UI UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | Všeobecné databázy štýlov a „vkusu“ | weby bez vlastnej identity | <span class="badge bad">nie</span>, Trubbo identitu má |
| [Figma MCP](https://github.com/figma/mcp-server-guide) | Prepojenie na návrhy vo Figme | tímy, ktoré navrhujú vo Figme | <span class="badge bad">nie</span>, Figmu nepoužívaš |
| Skilly pre Remotion | Animácia, titulky, export | promo videá | <span class="badge info">už nainštalované</span> |

Nenašlo sa: žiadny skill na jednotnosť ilustrácií a ikon, žiadny hotový nástroj „vyrob varianty, človek vyberie“. To druhé u teba pokrývajú rozhodovacie stránky.

Upozornenie: počty hviezdičiek pri Impeccable a Taste Skill (vyše 120 tisíc) nedokazujú lepší výsledok; nezávislé porovnanie kvality som nenašiel. Každý cudzí skill sú cudzie pokyny pre agenta, pred inštaláciou ho celý prečítam.

## Čo je moderné

### Web

- **„Ukáž ruku“.** Prognózy na 2027 sa zhodujú: viditeľná ručná práca, kresba, zrno, tlačový vzhľad, rozloženia mimo šablóny. Falošné papierové filtre už pôsobia ako AI; cení sa skutočná kresba a ukázaný postup. ([Studio 2am](https://studio2am.co/blogs/news/2027s-design-forecasts-all-say-the-same-thing-show-your-hand), [We and the Color](https://weandthecolor.com/the-top-10-graphic-design-trends-for-2027-are-about-process-not-ai/212398))
- **Nadpis ako obrázok.** Veľké výrazné písmo v nadpise, pokojné čitateľné v texte. ([Lovart](https://www.lovart.ai/blog/color-typography-branding-trends-2027), [Creative Bloq](https://www.creativebloq.com/design/fonts-typography/breaking-rules-and-bringing-joy-top-typography-trends-for-2026))
- **Krémové pozadie s pätkovým nadpisom je presýtené**, zdroje sa nezhodnú, či ešte pôsobí ľudsky. Trubbo ho nemá, netreba tam ísť.
- **Skutočný produkt namiesto makiet**, jedna jasná výzva. ([DesignRush](https://www.designrush.com/best-designs/apps/trends/app-landing-pages))
- Porovnateľný štýl: [Headspace](https://www.headspace.com) (oblé ilustrácie, pokojné farby), [Cash App](https://cash.app) (farebné plochy, veľké písmo).

### Promo a sociálne siete

- **Menej lesku, viac pravosti.** Krátke video ide od vyleštenej reklamy k spontánnemu. ([Adobe](https://www.adobe.com/express/learn/blog/2026-social-media-trends), [Digiday](https://www.digiday.com/media/after-an-oversaturation-of-ai-generated-content-creators-authenticity-and-messiness-are-in-high-demand/))
- **Titulky sú základ**, video musí fungovať bez zvuku. Bežný „tvorcovský“ štýl sú trojfarebné skákajúce titulky a husté strihy; vlastný pokojný štýl sa od toho odlíši. ([Opus](https://www.opus.pro/blog/editing-aesthetics-dominating-short-form-2026))
- **Odpor voči obsahu z AI je merateľný** (prieskumy s rôznou metodikou): 65 % ľudí hovorí, že značky robia priveľa AI obsahu a 57 % im preto menej verí (Gartner, 9/2026, cez sekundárne zdroje); 78 % vníma reklamy s AI ako menej pravé ([Harris Poll](https://marketingbrew.com/stories/harris-poll-ai-fatigue-less-trust-ai-generated-ads-cannes-lions)); 32 % by značke verilo menej, 15 % viac (YouGov).
- **Snímky v App Store:** príbeh cez celú sadu, jeden prínos na obrázok, prvok pozadia prechádzajúci cez viac snímok. ([AppFollow](https://www.appfollow.io/blog/app-screenshots-guide-for-app-store-optimization/))

### iOS

- **iOS 27 dal používateľom posuvník priehľadnosti Liquid Glass.** Ovládacie prvky vyzerajú u každého inak, obsah musí ostať čitateľný pri oboch krajných polohách. ([MacRumors](https://www.macrumors.com/2026/06/10/how-liquid-glass-is-changing-in-ios-27/))
- **Apple Design Awards 2026** oceňujú jednu výraznú osobnosť nad systémovým správaním a vlastnú animáciu viazanú na obsah. To podporuje smer „pokojne, obsah prvý, vlastné ilustrácie“. ([Apple](https://www.apple.com/newsroom/2026/06/apple-reveals-winners-of-the-2026-apple-design-awards/))

## Návrhy pre Trubbo

Nič z toho nemení schválené dizajny; ide o zjednotenie, dotiahnutie okrajov a pravidlá pre budúcu prácu.

### Základ pre všetko

1. **Vizuálne pravidlá Trubbo ako jeden súbor** vedľa pravidiel pre texty. Obsah: písma a kde sa ktoré používa, farby, zaoblenie, ilustračný štýl z 12-01, čo je zakázané (prechody, žiara, emoji ako ikony, systémové písmo, mriežka rovnakých kariet) a pri každom pravidle dôvod. Agent ho číta pred každou vizuálnou prácou na webe, promo aj v appke. Najväčší prínos, žiadna cena.
2. **Kontrola pohľadom pri každej zmene vzhľadu:** vykresliť, porovnať s pravidlami, opraviť. Pre web cez prehliadač, pre appku cez simulátor.
3. **frontend-design nainštalovať pre prácu na webe**, Impeccable pustiť raz ako audit webu a appky a z nálezov vybrať, čo dáva zmysel.

### Web

4. **Stránky hry, pozvánky a 404 zjednotiť s hlavnou stránkou.** Dnes majú systémové písmo a vycentrovaný obsah, pôsobia ako iný produkt. Práve cez pozvánku prichádzajú noví ľudia.
5. **Časť „ako to funguje“:** mriežku krokov nahradiť tvojimi ilustráciami situácií (rovnaký štýl ako úvodné nastavenie v appke).
6. **Ukázať ruku:** krátka sekcia alebo blogový článok o tom, ako vznikajú otázky a ilustrácie. Je to presne to, čo prognózy cenia a AI stránky nemajú.
7. **Rozhodnúť písmo nadpisov:** web má Calistogu, appka a videá Rethink Sans. Buď to vedome nechať (web výraznejší), alebo zjednotiť.

### Promo

8. **Ukážkové video appky:** jemné žiariace kruhy na sivom pozadí nahradiť plochou farbou kategórie ako vo zvyšku videí.
9. **Ilustrácie z novej sady do videí a karuselov**, aby web, appka a siete mali jeden rukopis.
10. **Vlastný štýl titulkov** zapísaný v pravidlách (jedna farba, pokojný nástup), nie tvorcovské šablóny.
11. **Snímky v App Store ako príbeh** s prvkom prechádzajúcim cez snímky, pri najbližšej aktualizácii.
12. **Rámik telefónu** vo videách: zvážiť obrazovku bez rámika alebo len v časti záberov.

### Appka

13. **Zdieľaná karta:** jediný farebný prechod v appke (fialová do modrej) je zároveň najtypickejší znak AI vzhľadu a ide von na siete. Nahradiť plochou farbou.
14. **Čitateľnosť pri posuvníku priehľadnosti iOS 27:** raz prejsť hlavné obrazovky pri oboch krajných polohách.
15. **Ilustrácie ďalej v rovnakom štýle** tam, kde sú dnes len texty (prázdne stavy, koniec kvízu), postupne a bez zmeny rozloženia.

## Medzery v rešerši

- Príklady dobre navrhnutých webov sú z prehľadových článkov, galérie ako Godly či Awwwards sa nepodarilo prečítať.
- K pohybu na webe, karuselom a k zvuku a haptike v appkách sa nenašli spoľahlivé zdroje.
- Väčšina trendových zdrojov sú blogy agentúr a predajcov; brať ako smer, nie ako dôkaz.
- Text samotného skillu frontend-design a kvalita výstupu UI UX Pro Max neboli overené.

## Zdroje

1. [Anthropic: Prompting for frontend aesthetics](https://platform.claude.com/cookbook/coding-prompting-for-frontend-aesthetics) — zoznam znakov a tri stratégie
2. [Anthropic: frontend-design plugin](https://claude.com/marketplace/plugins/frontend-design) — oficiálny skill
3. [Impeccable](https://github.com/pbakaus/impeccable) a [katalóg znakov](https://impeccable.style/slop) — kontrolný zoznam, režim pre iOS
4. [Emil Kowalski: Agents with taste](https://emilkowal.ski/ui/agents-with-taste) — ako zapísať vlastný vkus ako pravidlá
5. [Vercel: Web interface guidelines](https://vercel.com/design/guidelines) — detaily ovládania a prístupnosť
6. [AvdLee: SwiftUI Agent Skill](https://github.com/AvdLee/SwiftUI-Agent-Skill) — SwiftUI a Liquid Glass
7. [Anthropic: Claude Design](https://www.anthropic.com/news/claude-design-anthropic-labs) — dizajnový systém a prototypy
8. [Studio 2am: prognózy 2027](https://studio2am.co/blogs/news/2027s-design-forecasts-all-say-the-same-thing-show-your-hand) — „ukáž ruku“
9. [We and the Color: trendy 2027](https://weandthecolor.com/the-top-10-graphic-design-trends-for-2027-are-about-process-not-ai/212398) — postup ako dôkaz
10. [Made Good Designs: písma](https://madegooddesigns.com/trending-fonts/) — posun od geometrických písiem
11. [Harris Poll cez Marketing Brew](https://marketingbrew.com/stories/harris-poll-ai-fatigue-less-trust-ai-generated-ads-cannes-lions) — dôvera a AI reklamy
12. [Brand24: prečo ľudia neznášajú AI obsah](https://brand24.com/blog/why-people-hate-ai-content-report/) — 48 % zmienok negatívnych
13. [Digiday: pravosť a neuhladenosť](https://www.digiday.com/media/after-an-oversaturation-of-ai-generated-content-creators-authenticity-and-messiness-are-in-high-demand/)
14. [MacRumors: Liquid Glass v iOS 27](https://www.macrumors.com/2026/06/10/how-liquid-glass-is-changing-in-ios-27/)
15. [Apple Design Awards 2026](https://www.apple.com/newsroom/2026/06/apple-reveals-winners-of-the-2026-apple-design-awards/)
16. [AppFollow: snímky v App Store](https://www.appfollow.io/blog/app-screenshots-guide-for-app-store-optimization/)
