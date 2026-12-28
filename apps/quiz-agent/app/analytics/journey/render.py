"""One self-contained HTML page from a ``Report`` (#268). In Slovak, for the founder.

Only counts and shares reach the page, never an id, a name or an answer.
Question texts are our own library; custom packs are left out in ``load``.
"""

from __future__ import annotations

from html import escape

from .metrics import (
    ACTIVE_STATES,
    CURRENT,
    MIN_CASES,
    NEW,
    REACTIVATED,
    RESURRECTED,
    Growth,
    Report,
    Share,
    Story,
    week_start,
)

STATE = {
    "new": "Noví",
    "current": "Stáli",
    "reactivated": "Vrátili sa po pauze",
    "resurrected": "Vrátili sa po dlhej dobe",
    "cooling": "Hrali pred pár dňami",
    "fading": "Nehrali najviac mesiac",
    "dormant": "Nehrali dlhšie",
}
COLOR = {CURRENT: "s1", NEW: "s2", REACTIVATED: "s3", RESURRECTED: "s4"}
LEVER = {
    "installs": "O 10 % viac nových hráčov",
    "new": "Noví prídu aj ďalší týždeň",
    "current": "Stáli prídu aj ďalší týždeň",
    "reactivated": "Tí po pauze ostanú aj ďalší týždeň",
    "resurrected": "Tí po dlhej dobe ostanú aj ďalší týždeň",
    "fading": "Vráti sa niekto, kto pár týždňov nehral",
    "dormant": "Vráti sa niekto, kto dlho nehral",
}
STEP = {
    "opened": "Otvorili appku",
    "started": "Spustili kvíz",
    "answered": "Odpovedali aspoň na jednu otázku",
    "finished": "Dohrali kvíz do konca",
    "second_round": "Zahrali druhý kvíz",
    "came_back": "Prišli hrať aj v iný deň (do týždňa)",
}
HABIT = {
    "*finished": "Dohrali kvíz do konca",
    "*two_rounds": "Zahrali aspoň dva kvízy",
    "*voice_answer": "Odpovedali hlasom",
    "*mostly_right": "Trafili aspoň 60 % otázok",
    "*daily": "Hrali dennú výzvu",
    "voice_command": "Použili hlasový povel",
    "voice_capture_failed": "Telefónu sa nepodarilo nahrať odpoveď",
    "transcription_failed": "Server nerozumel odpovedi",
    "read_aloud_failed": "Otázka sa neprečítala",
    "error_shown": "Videli chybovú obrazovku",
    "quiz_abandoned": "Ukončili kvíz predčasne",
    "question_skipped": "Preskočili otázku",
    "home_category_picker_opened": "Vyberali kategórie",
    "home_settings_opened": "Otvorili nastavenia",
    "family_mode_changed": "Prepli na „S deťmi“",
    "together_opened": "Pozreli si hru spolu",
    "room_joined": "Pripojili sa k hre spolu",
    "room_created": "Založili hru spolu",
    "profile_opened": "Otvorili profil",
    "paywall_viewed": "Videli ponuku Plus alebo balíka",
    "quota_hit": "Narazili na mesačný limit",
    "voice_quota_hit": "Narazili na limit hlasu",
    "quiz_shared": "Poslali kvíz odkazom",
    "question_reported": "Nahlásili otázku",
}
KIND = {
    "solo": "Sólo",
    "daily": "Denná výzva",
    "together": "Hra spolu",
    "kids": "S deťmi",
    "pack": "Vlastný balík",
    "shared": "Kvíz od kamaráta",
    "?": "Nezaznamenané",
}
END = {
    "finished": ("Dohrané", "s1"),
    "quit": ("Ukončené hráčom", "s2"),
    "vanished": ("Zavretá appka", "s3"),
    "error": ("Chyba", "s8"),
    "limit": ("Limit", "s4"),
    "guest": ("Hosť v hre", "s7"),
}
OFFER = {
    "quota": "Vyčerpaný mesačný limit",
    "voice_limit": "Vyčerpaný hlas",
    "profile": "Profil",
    "settings": "Nastavenia",
    "completion": "Koniec kvízu",
    "home": "Úvod",
}
MONEY = {
    "active": "Hrali",
    "limit": "Narazili na limit",
    "paywall": "Videli ponuku",
    "tried": "Skúsili kúpiť",
    "bought": "Kúpili",
}
LANGUAGE = {
    "sk": "slovenčina",
    "cs": "čeština",
    "en": "angličtina",
    "uk": "ukrajinčina",
}
LANGUAGE |= {"all": "spolu", "?": "neznámy"}
DIFFICULTY = {"easy": "ľahká", "medium": "stredná", "hard": "ťažká"}

FOOTER = (
    "Hrať znamená odpovedať aspoň na jednu otázku. Dnešok a tento týždeň sa ešte "
    "nerátajú do návratov. Kto raz otvoril testovaciu verziu, ráta sa ako tester."
)

e = escape


def pct(x: float | None, digits: int = 0) -> str:
    return "–" if x is None else f"{x * 100:.{digits}f} %".replace(".", ",")


def signed(x: float) -> str:
    return f"{'+' if x >= 0 else '−'}{abs(x) * 100:.0f} %"


def num(n: float) -> str:
    return f"{n:,.0f}".replace(",", " ")


def cases(s: Share) -> str:
    return f"{num(s.hits)} z {num(s.n)}"


def range_(s: Share) -> str:
    if not s.interval:
        return ""
    low, high = s.interval
    return f"skutočne asi {low * 100:.0f} až {high * 100:.0f} %"


def weak(s: Share) -> str:
    return "" if s.enough else '<span class="few">málo hráčov</span>'


def bar(label: str, s: Share, color: str = "s1", note: str = "") -> str:
    width = (s.value or 0) * 100
    tip = f"{label}: {cases(s)}, {range_(s)}"
    return (
        f'<div class="bar" data-tip="{e(tip)}"><span class="bl">{e(label)}</span>'
        f'<span class="track"><i class="{color}" style="width:{width:.1f}%"></i></span>'
        f'<b>{pct(s.value)}</b><span class="bn">{e(note or cases(s))}</span></div>'
    )


def table(head: list[str], rows: list[list[str]], numeric_from: int = 1) -> str:
    if not rows:
        return ""

    def cell(tag, i, v):
        cls = ' class="n"' if i >= numeric_from else ""
        return f"<{tag}{cls}>{v}</{tag}>"

    h = "".join(cell("th", i, e(x)) for i, x in enumerate(head))
    b = "".join(
        "<tr>" + "".join(cell("td", i, x) for i, x in enumerate(r)) + "</tr>"
        for r in rows
    )
    return f'<div class="scroll"><table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>'


def details(title: str, body: str) -> str:
    return f"<details><summary>{e(title)}</summary>{body}</details>"


def section(title: str, lead: str, *body: str) -> str:
    inner = "".join(body) or '<p class="empty">Zatiaľ žiadne údaje.</p>'
    return f"<section><h2>{e(title)}</h2><p class='lead'>{lead}</p>{inner}</section>"


def tile(label: str, value: str, note: str = "") -> str:
    return (
        f'<div class="tile"><span>{e(label)}</span><b>{e(value)}</b>'
        f"<small>{e(note)}</small></div>"
    )


def growth_chart(g: Growth, label) -> str:
    """Stacked columns: active players by state, one column per unit."""
    totals = [
        sum(g.counts.get(u, {}).get(s, 0) for s in ACTIVE_STATES) for u in g.units
    ]
    top = max(totals, default=0)
    if not top:
        return '<p class="empty">Zatiaľ nikto nehral.</p>'
    order = (CURRENT, NEW, REACTIVATED, RESURRECTED)
    step = 1 if len(g.units) <= 14 else 7
    cols = []
    for i, (u, total) in enumerate(zip(g.units, totals, strict=True)):
        c = g.counts.get(u, {})
        tip = f"{label(u)}: {total} hráčov. " + ", ".join(
            f"{STATE[s].lower()} {c.get(s, 0)}" for s in order if c.get(s, 0)
        )
        parts = "".join(
            f'<i class="{COLOR[s]}" style="flex:{c[s]} 0 0"></i>'
            for s in reversed(order)
            if c.get(s, 0)
        )
        # The newest column always has its date; older ones count back from it.
        dated = (len(g.units) - 1 - i) % step == 0
        name = e(label(u)) if dated else ""
        value = total if total and (step == 1 or total == top) else ""
        cols.append(
            f'<div class="col" data-tip="{e(tip)}"><em>{value}</em>'
            f'<div class="stack" style="height:{total / top * 100:.1f}%">{parts}</div>'
            f"<span>{name}</span></div>"
        )
    keys = "".join(
        f'<span><i class="{COLOR[s]}"></i>{e(STATE[s])}</span>' for s in order
    )
    rows = [
        [e(label(u)), *(str(g.counts.get(u, {}).get(s, 0)) for s in order), str(t)]
        for u, t in zip(g.units, totals, strict=True)
    ]
    return (
        f'<div class="legend">{keys}</div><div class="cols">{"".join(cols)}</div>'
        + details(
            "Tabuľka", table(["Obdobie", *(STATE[s] for s in order), "Spolu"], rows)
        )
    )


def retention_table(g: Growth, unit: str) -> str:
    rows = [
        [e(STATE[s]), pct(r.value), cases(r) + " " + weak(r), e(range_(r))]
        for s, r in g.retention.items()
        if r.n
    ]
    return table(["Kto", f"Hral aj ďalší {unit}", "Prípadov", "Rozptyl"], rows)


def heat(share: Share) -> str:
    if share.value is None:
        return "<td></td>"
    step = min(6, int(share.value * 10)) if share.hits else 0
    return f'<td class="n h{step}" data-tip="{e(cases(share))}">{pct(share.value)}</td>'


def cohort_table(r: Report) -> str:
    if not r.cohorts:
        return ""
    width = max((len(c[2]) for c in r.cohorts), default=0)
    head = "".join(f'<th class="n">+{k} týž.</th>' for k in range(1, width + 1))
    rows = "".join(
        f"<tr><td>{week_start(w):%-d. %-m.}</td><td class='n'>{n}</td>"
        + "".join(heat(s) for s in shares)
        + "<td></td>" * (width - len(shares))
        + "</tr>"
        for w, n, shares in r.cohorts
    )
    return (
        '<div class="scroll"><table class="heat"><thead><tr><th>Prvý kvíz v týždni</th>'
        f'<th class="n">Hráčov</th>{head}</tr></thead><tbody>{rows}</tbody></table></div>'
    )


def findings(r: Report) -> list[str]:
    """Plain sentences the numbers support. Silent where there are too few cases."""
    out = []
    steps = [s for s in r.funnel[1:] if s.of_previous.enough]
    if steps:
        worst = min(steps, key=lambda s: s.of_previous.value)
        lost = worst.of_previous.n - worst.of_previous.hits
        out.append(
            f"<b>Najviac hráčov strácame tu: „{e(STEP[worst.key])}“.</b> Spraví to "
            f"{cases(worst.of_previous)} z tých, čo prešli krok predtým. "
            f"Odíde ich {num(lost)}."
        )
    solid = [x for x in r.weekly_levers if x.cases >= MIN_CASES]
    if len(solid) >= 2:
        best = solid[0]
        installs = next((x for x in solid if x.key == "installs"), None)
        line = (
            f"<b>Najviac by pomohlo: {e(LEVER.get(best.key, best.key).lower())}.</b> "
            f"Zlepšenie o desatinu by o 12 týždňov dalo {signed(best.change)} hrajúcich."
        )
        if installs and installs is not best:
            line += f" Desatina nových hráčov navyše {signed(installs.change)}."
        out.append(line)
    clear = [h for h in r.habits if h.clear]
    if clear:
        h = clear[0]
        out.append(
            f"<b>S návratom najviac súvisí „{e(HABIT.get(h.key, h.key))}“ v prvý deň.</b> "
            f"Vrátilo sa {pct(h.with_it.value)} takých hráčov, ostatných "
            f"{pct(h.without.value)}."
        )
    voice = r.voice.get("all")
    if voice and voice.enough:
        out.append(
            f"<b>Hlas zachytí odpoveď na prvý raz v {pct(voice.value)} prípadov</b> "
            f"({cases(voice)})."
        )
    first = r.first_question.results
    if first.total() >= 10 and first["correct"] / first.total() < 0.3:
        out.append(
            f"<b>Prvú otázku trafí málokto:</b> správne ju malo {first['correct']} "
            f"z {first.total()} hráčov. Prvý dojem je teda neúspech."
        )
    if (r.top_player_share or 0) >= 0.25:
        out.append(
            f"<b>Pozor na skreslenie:</b> jeden hráč dal {pct(r.top_player_share)} "
            "všetkých odpovedí."
        )
    if r.players and not steps:
        out.append(
            f"<b>Na závery je hráčov zatiaľ málo.</b> Pod {MIN_CASES} prípadov je "
            "percento skôr náhoda, preto ho tu za záver nevydávam."
        )
    return out


def split_table(groups: dict, name) -> str:
    rows = [
        [e(name(k)), str(steps[0].n), *(pct(s.of_start.value) for s in steps[1:])]
        for k, steps in list(groups.items())[:8]
    ]
    return table(
        ["", "Hráčov", *(STEP[s.key] for s in next(iter(groups.values()))[1:])], rows
    )


def question_rows(qs) -> str:
    return table(
        ["Otázka", "Štítok", "Správne", "Preskočené", "Odpovedí"],
        [
            [
                e(q.text),
                e(DIFFICULTY.get(q.difficulty, "–")),
                pct(q.correct / q.answers),
                pct(q.skipped / q.answers),
                str(q.answers),
            ]
            for q in qs
        ],
    )


def days_word(n: int) -> str:
    if n == 0:
        return "prvý deň"
    return "o deň" if n == 1 else f"o {n} dni" if n < 5 else f"o {n} dní"


RESULT = {
    "correct": ("✓", "ok", "správne"),
    "incorrect": ("✕", "no", "nesprávne"),
    "partially_correct": ("≈", "ok", "čiastočne správne"),
    "skipped": ("↷", "sk", "bez odpovede"),
}
ANSWER = {
    "correct": "Správne",
    "partly": "Čiastočne správne",
    "wrong": "Nesprávne",
    "skipped": "Preskočené",
    "late": "Vypršal čas",
}


def marks(results: tuple[str, ...]) -> str:
    """One sign per question, in the order played."""
    out = "".join(
        f'<i class="m {cls}" data-tip="{i}. otázka: {name}">{sign}</i>'
        for i, (sign, cls, name) in enumerate(
            (RESULT.get(x, ("?", "sk", "neznáme")) for x in results), 1
        )
    )
    return f'<span class="marks">{out}</span>' if out else ""


def story(s: Story) -> str:
    """One player's rounds as a row of small cards, oldest first."""
    cards = []
    for r in s.rounds[:12]:
        planned = f" z {r.planned}" if r.planned else ""
        notes = [f"{r.answers}{planned} otázok"]
        if r.timed:
            notes.append("na čas")
        if r.timeouts:
            notes.append(f"čas vypršal {r.timeouts}×")
        if r.voice_answers or r.voice_failed:
            notes.append(f"hlasom {r.voice_answers}")
        if r.voice_failed:
            notes.append(f"hlas zlyhal {r.voice_failed}×")
        end, color = END[r.end]
        after = f" po {_wait(r.seconds)}" if r.seconds is not None else ""
        cards.append(
            f"<li><small>{days_word(r.day_after)}</small>"
            f"<b>{e(KIND.get(r.kind or '?', r.kind or '?'))}</b>"
            f"{marks(r.results)}<span>{e(', '.join(notes))}</span>"
            f'<span><i class="dot {color}"></i>{e(end)}{after}</span></li>'
        )
    if len(s.rounds) > 12:
        cards.append(f"<li><b>a ďalších {len(s.rounds) - 12}</b></li>")
    tags = [
        label
        for on, label in (
            (s.limit, "narazil na limit"),
            (s.paywall, "videl ponuku"),
            (s.bought, "kúpil"),
        )
        if on
    ]
    if not s.rounds:
        did = [HABIT[x].lower() for x in s.first_day_events if x in HABIT]
        tags.append(
            "kvíz nespustil" + (f" ({', '.join(did)})" if did else ", nič iné neskúsil")
        )
    head = (
        f"{s.first_day:%-d. %-m.}, {LANGUAGE.get(s.language, s.language)}, "
        f"verzia {s.app_version}"
    )
    tail = f" · {', '.join(tags)}" if tags else ""
    return (
        f'<div class="story"><p>{e(head)}{e(tail)}</p>'
        + (f"<ol>{''.join(cards)}</ol>" if cards else "")
        + "</div>"
    )


def _wait(seconds: float | None) -> str:
    if seconds is None:
        return "–"
    if seconds < 90:
        return f"{seconds:.0f} s"
    if seconds < 5400:
        return f"{seconds / 60:.0f} min"
    return f"{seconds / 3600:.0f} h"


def body(r: Report, audience: str) -> str:
    who = {
        "store": "hráči z App Store, bez testerov",
        "testers": "testeri",
        "all": "všetci vrátane testerov",
    }[audience]
    unknown = (
        f" Pri starších hráčoch ({num(r.unknown_channel)}) nevieme, z ktorej verzie sú, "
        "preto tu nie sú."
        if r.unknown_channel and audience != "all"
        else ""
    )
    points = "".join(f"<li>{x}</li>" for x in findings(r))
    tiles = "".join(
        [
            tile(
                "Hrali za 7 dní", num(r.active_7), f"týždeň predtým {r.active_7_before}"
            ),
            tile("Noví za 7 dní", num(r.new_7), f"týždeň predtým {r.new_7_before}"),
            tile(
                "Hrali za 28 dní",
                num(r.active_28),
                f"z {num(r.played)}, čo hrali niekedy",
            ),
            tile(
                "Od otvorenia po odpoveď",
                _wait(r.first_answer_median_s),
                "polovica hráčov",
            ),
        ]
    )
    parts = [
        f"<header><h1>Cesta hráča</h1><p>{r.today:%-d. %-m. %Y}, {e(who)}</p></header>",
        f'<section class="top"><h2>Čo z toho vychádza</h2><ul>{points}</ul></section>'
        if points
        else "",
        f'<div class="tiles">{tiles}</div>',
        section(
            "Od prvého otvorenia po návrat",
            "Len hráči, ktorí appku otvorili prvý raz pred viac ako týždňom, takže mali "
            "čas vrátiť sa. Každý krok ráta iba tých, čo prešli všetky predtým.",
            *(
                bar(
                    STEP[s.key],
                    s.of_start,
                    note=f"{num(s.n)}"
                    + (f", {pct(s.of_previous.value)} z kroku predtým" if i else ""),
                )
                for i, s in enumerate(r.funnel)
                if r.funnel[0].n
            ),
            details(
                "Podľa jazyka",
                split_table(r.funnel_by_language, lambda k: LANGUAGE.get(k, k)),
            )
            + details(
                "Podľa verzie pri prvom otvorení", split_table(r.funnel_by_version, str)
            )
            if r.funnel_by_language
            else "",
        ),
        section(
            "Poslední hráči, jeden po druhom",
            "Bez mena a bez čísla hráča. Kým je ich málo, povie toto viac než percentá: "
            "vidno, kde presne kto skončil. ✓ správne, ≈ čiastočne, ✕ nesprávne, ↷ bez odpovede (preskočená "
            "alebo vypršal čas).",
            "".join(story(x) for x in r.stories[:10]),
            details("Ďalší", "".join(story(x) for x in r.stories[10:]))
            if len(r.stories) > 10
            else "",
        ),
        section(
            "Kto hrá každý týždeň",
            "Hráči rozdelení podľa toho, či sú noví, stáli alebo sa vrátili. "
            "Takto rast sleduje Duolingo. Zdravý rast má každý týždeň viac stálych.",
            growth_chart(r.weekly, lambda u: f"{week_start(u):%-d. %-m.}"),
            retention_table(r.weekly, "týždeň"),
        ),
        section(
            "Čo by najviac pomohlo",
            "Výpočet: keby sa jediná vec zlepšila o desatinu a ostatné ostalo, "
            "koľko viac ľudí by hralo o 12 týždňov. Je to odhad zo súčasných čísel, nie sľub.",
            table(
                ["Čo sa zlepší", "Hrajúcich navyše", "Z koľkých prípadov"],
                [
                    [
                        e(LEVER.get(x.key, x.key)),
                        signed(x.change),
                        str(x.cases)
                        + (
                            ""
                            if x.cases >= MIN_CASES
                            else ' <span class="few">málo</span>'
                        ),
                    ]
                    for x in r.weekly_levers
                ],
            )
            if r.weekly_levers
            else "",
        ),
        section(
            "Návraty",
            "Koľko hráčov hralo znova po svojom prvom kvíze.",
            *(
                bar(name, s)
                for name, s in zip(
                    (
                        "Presne na druhý deň",
                        "Presne o 7 dní",
                        "Presne o 30 dní",
                        "Kedykoľvek do 7 dní",
                        "Kedykoľvek od 8. do 30. dňa",
                    ),
                    (s for _, s in r.returns),
                    strict=True,
                )
                if s.n
            ),
            cohort_table(r),
            details(
                "Po dňoch",
                growth_chart(
                    r.daily, lambda u: f"{type(r.today).fromordinal(u):%-d. %-m.}"
                )
                + retention_table(r.daily, "deň"),
            ),
        ),
        section(
            "Čo v prvý deň súvisí s návratom",
            "Porovnanie hráčov, ktorým sa to v prvý deň stalo, s ostatnými. Súvislosť nie je "
            "príčina: kto hrá rád, robí všetkého viac. Jasné sú len riadky s bodkou.",
            table(
                ["V prvý deň", "Vrátili sa do týždňa", "Ostatní", "Rozdiel", "Hráčov"],
                [
                    [
                        ('<i class="dot"></i>' if h.clear else "")
                        + e(HABIT.get(h.key, h.key)),
                        pct(h.with_it.value),
                        pct(h.without.value),
                        f"{h.difference * 100:+.0f} b.".replace("-", "−"),
                        str(h.with_it.n),
                    ]
                    for h in r.habits
                ],
            )
            if r.habits
            else "",
        ),
        section(
            "Úplne prvá otázka",
            "Ako dopadla prvá otázka, ktorú hráč v Trubbe dostal, a či pokračoval druhou.",
            table(
                ["Prvá otázka", "Hráčov", "Pokračovali druhou"],
                [
                    [
                        e(RESULT.get(k, ("", "", "neznáme"))[2].capitalize()),
                        str(n),
                        cases(r.first_question.stayed[k]),
                    ]
                    for k, n in r.first_question.results.most_common()
                ],
            ),
        ),
        section(
            "Ako dopadnú otázky",
            "Všetky otázky, ktoré hráči dostali.",
            *(
                bar(ANSWER[k], Share(r.answer_kinds[k], r.answer_kinds.total()))
                for k in ANSWER
                if r.answer_kinds[k]
            ),
        ),
        section(
            "Priebeh kvízu",
            "Koľko spustených kvízov sa dostalo aspoň po danú otázku a ako skončili.",
            *(bar(f"{k}. otázka", s) for k, s in r.survival if s.n),
            table(
                ["Ako skončil", "Kvízov", "Podiel"],
                [
                    [
                        f'<i class="dot {END[k][1]}"></i>{e(END[k][0])}',
                        str(n),
                        pct(n / r.ends.total()),
                    ]
                    for k, n in r.ends.most_common()
                ],
            )
            if r.ends
            else "",
            table(
                ["Druh hry", "Kvízov", "Hráčov", "Dohrané", "Hrali ho viac ráz"],
                [
                    [
                        e(KIND.get(k.kind, k.kind)),
                        str(k.rounds),
                        str(k.players),
                        pct(k.finished.value),
                        pct(k.again.value),
                    ]
                    for k in r.kinds
                ],
            )
            if r.kinds
            else "",
        ),
        section(
            "Hlas",
            "Ako často Trubbo zachytí hlasovú odpoveď na prvý raz.",
            *(
                bar(LANGUAGE.get(k, k).capitalize(), s, "s3")
                for k, s in sorted(r.voice.items(), key=lambda i: -i[1].n)
            ),
        ),
        section(
            "Nákupy",
            "Koľko hráčov sa kam dostalo. Nie je to rad krokov: ponuka sa dá otvoriť aj bez limitu.",
            table(["", "Hráčov"], [[e(MONEY[k]), num(n)] for k, n in r.money]),
            table(
                ["Kde videli ponuku", "Hráčov", "Kúpili do dňa"],
                [
                    [e(OFFER.get(o.source, o.source)), str(o.players), cases(o.bought)]
                    for o in r.offers
                ],
            )
            if r.offers
            else "",
        ),
        section(
            "Otázky",
            "Podiel správnych, keď hráč odpovedal. Preskočené sa nerátajú.",
            *(
                bar(DIFFICULTY[k].capitalize(), r.difficulty[k], "s2")
                for k in ("easy", "medium", "hard")
                if k in r.difficulty
            ),
            *(
                details(f"{title} ({len(qs)})", question_rows(qs))
                for title, qs in zip(
                    (
                        "Označené ako ľahké, ale trafí ich málokto",
                        "Označené ako ťažké, ale trafí ich skoro každý",
                        "Často preskakované",
                    ),
                    r.odd,
                    strict=True,
                )
                if qs
            ),
        ),
        f"<footer><p>{FOOTER}{unknown}</p></footer>",
    ]
    return "".join(parts)


CSS = """
:root{color-scheme:light;--bg:#f4f5f7;--card:#fff;--ink:#111214;--ink2:#5a5e69;--line:#e3e5ea;
--track:#eceef2;--s1:#257de0;--s2:#f47230;--s3:#00b894;--s4:#f2a600;--s8:#ec4647;
--h0:#f4f5f7;--h1:#cce3fd;--h2:#b6d5f8;--h3:#9dc8f7;--h4:#84b9f3;--h5:#6aabf1;--h6:#519ced;--hi:#111214}
@media(prefers-color-scheme:dark){:root:not([data-theme=light]){color-scheme:dark;--bg:#0f1014;--card:#191919;
--ink:#efefef;--ink2:#a3a6ae;--line:#2c2d33;--track:#26272c;--s1:#338ced;--s2:#e76624;--s3:#00a888;
--s4:#d28e05;--s8:#eb6263;--h0:#1f2024;--h1:#0e3d7e;--h2:#0f4a96;--h3:#1757ac;--h4:#1b64be;--h5:#2370cd;
--h6:#257de0;--hi:#fff}}
:root[data-theme=dark]{color-scheme:dark;--bg:#0f1014;--card:#191919;--ink:#efefef;--ink2:#a3a6ae;
--line:#2c2d33;--track:#26272c;--s1:#338ced;--s2:#e76624;--s3:#00a888;--s4:#d28e05;--s8:#eb6263;
--h0:#1f2024;--h1:#0e3d7e;--h2:#0f4a96;--h3:#1757ac;--h4:#1b64be;--h5:#2370cd;--h6:#257de0;--hi:#fff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:16px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
main{max-width:900px;margin:0 auto;padding:28px 16px 60px}
h1{font-size:32px;line-height:1.1;margin:0}header p,.lead,footer{color:var(--ink2)}header p{margin:6px 0 20px}
h2{font-size:20px;margin:0 0 4px}.lead{margin:0 0 18px;max-width:68ch;font-size:15px}
section{background:var(--card);border-radius:18px;padding:22px 20px;margin:14px 0}
.top ul{margin:10px 0 0;padding-left:20px}.top li{margin:8px 0;max-width:72ch}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:14px}
.tile{background:var(--card);border-radius:18px;padding:16px 18px;display:flex;flex-direction:column}
.tile span,.tile small{color:var(--ink2);font-size:14px}.tile b{font-size:30px;line-height:1.25}
.bar{display:grid;grid-template-columns:minmax(0,260px) minmax(60px,1fr) 52px minmax(0,190px);gap:12px;
align-items:center;padding:5px 0;font-size:15px}.bar b{text-align:right;font-variant-numeric:tabular-nums}
.bn{color:var(--ink2);font-size:13px}.track{background:var(--track);height:14px;border-radius:0 4px 4px 0;overflow:hidden}
.track i{display:block;height:100%;border-radius:0 4px 4px 0}
.s1{background:var(--s1)}.s2{background:var(--s2)}.s3{background:var(--s3)}.s4{background:var(--s4)}.s8{background:var(--s8)}
@media(max-width:640px){.bar{grid-template-columns:1fr auto;gap:2px 10px}.bl{grid-column:1/-1}
td:first-child{min-width:130px}.cols .col:nth-last-child(even)>span{display:none}
.track{grid-column:1}.bar b{grid-column:2;grid-row:2}.bn{grid-column:1/-1}}
.scroll{overflow-x:auto;margin-top:14px}table{border-collapse:collapse;width:100%;font-size:14px}
th{color:var(--ink2);font-weight:500;text-align:left;vertical-align:bottom}
th,td{padding:8px 10px 8px 0;border-bottom:1px solid var(--line)}
.n{text-align:right;font-variant-numeric:tabular-nums}td.n{white-space:nowrap}
.heat td.n,.heat th.n{padding:8px}.h0{background:var(--h0)}
.h1,.h2,.h3,.h4,.h5,.h6{color:var(--hi)}.h1{background:var(--h1)}.h2{background:var(--h2)}
.h3{background:var(--h3)}.h4{background:var(--h4)}.h5{background:var(--h5)}.h6{background:var(--h6)}
.few{color:var(--ink2);font-size:12px;border:1px solid var(--line);border-radius:6px;padding:0 5px}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:7px}.dot:not([class*=" s"]){background:var(--s1)}
.story{border-top:1px solid var(--line);padding:12px 0}.story p{margin:0;font-size:15px}
.story ol{list-style:none;margin:8px 0 0;padding:0;display:flex;gap:8px;overflow-x:auto}
.story li{flex:0 0 150px;background:var(--bg);border-radius:12px;padding:9px 11px;font-size:13px;display:flex;flex-direction:column}
.marks{display:flex;flex-wrap:wrap;gap:3px;margin:5px 0}.m{font-style:normal;font-size:11px;line-height:17px;width:17px;text-align:center;
border-radius:5px;border:1px solid var(--line);color:var(--ink)}.ok{border-color:#0aac23}.no{border-color:#dc3c3d}.sk{color:var(--ink2)}
.story small,.story span{color:var(--ink2)}.s7{background:#6a4ce2}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:14px;color:var(--ink2)}
.legend i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px}
.cols{display:flex;align-items:flex-end;gap:2px;height:210px;margin:14px 0 30px;border-bottom:1px solid var(--line)}
.col{flex:1;height:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;position:relative;min-width:0}
.col em{font-style:normal;font-size:12px;color:var(--ink2)}.col>span{position:absolute;top:100%;margin-top:6px;
font-size:12px;color:var(--ink2);white-space:nowrap}
.stack{width:100%;max-width:24px;display:flex;flex-direction:column;gap:2px;border-radius:4px 4px 0 0;overflow:hidden;flex-shrink:1}
.stack i{min-height:1px}details{margin-top:14px}summary{cursor:pointer;color:var(--ink2);font-size:14px}
.empty{color:var(--ink2)}footer{font-size:14px;padding:6px 4px}
#tip{position:fixed;pointer-events:none;background:var(--ink);color:var(--bg);font-size:13px;padding:6px 9px;
border-radius:8px;max-width:260px;opacity:0;z-index:9}#tip.on{opacity:1}
"""

JS = """
const t=document.getElementById('tip');
function show(ev){const m=ev.target.closest('[data-tip]');if(!m){t.className='';return}
t.textContent=m.dataset.tip;t.className='on';const w=t.offsetWidth,h=t.offsetHeight;
t.style.left=Math.max(6,Math.min(innerWidth-w-6,ev.clientX+12))+'px';
t.style.top=(ev.clientY-h-12<4?ev.clientY+16:ev.clientY-h-12)+'px'}
document.addEventListener('pointermove',show);document.addEventListener('pointerdown',show);
"""


def page(r: Report, audience: str = "store") -> str:
    return (
        '<!DOCTYPE html><html lang="sk"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="robots" content="noindex"><title>Cesta hráča</title>'
        f"<style>{CSS}</style></head><body><main>{body(r, audience)}</main>"
        f'<div id="tip" role="status"></div><script>{JS}</script></body></html>'
    )
