"""Daily quiz on the web (#220, step 220.15): /sk/denny-kviz/ and /cs/denni-kviz/, playable without an install.

Texts: src/daily/<lang>.json. Questions: src/daily/questions.<lang>.json, a list of days with five questions each,
taken from the approved, web-checked stock with two wrong options written for the web. Everyone gets the same five on
the same local date: day number = days since EPOCH, modulo the number of days, so the page never runs dry.
The page loads only today's file (<page>/d/<number>.json); tomorrow's answers are not in its source.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

import topics

SLUGS = {"sk": "denny-kviz", "cs": "denni-kviz"}
EPOCH = "2026-12-30"  # local date of day 0; never change it, it would reshuffle everyone's day
SIZE = 5
OPTIONS = 3
CATEGORIES = {"entertainment", "food-everyday", "geography-world", "history", "movies-music", "science-nature", "sports"}
EVENTS = "https://api.trubbo.app"


def path(lang: str) -> str:
    return f"{topics.LANGS[lang]}{SLUGS[lang]}/"


def load(src: Path, lang: str) -> tuple[dict, list]:
    texts = json.loads((src / "daily" / f"{lang}.json").read_text("utf-8"))
    days = json.loads((src / "daily" / f"questions.{lang}.json").read_text("utf-8"))
    return texts, days


def lint(src: Path, dash: re.Pattern) -> list[str]:
    errors = []
    keys = {lang: set(load(src, lang)[0]) for lang in SLUGS}
    if keys["sk"] != keys["cs"]:
        errors.append(f"daily: text keys differ: {sorted(keys['sk'] ^ keys['cs'])}")
    for lang in SLUGS:
        texts, days = load(src, lang)
        values = [v for v in texts.values() if isinstance(v, str)] + texts["score"] + list(texts["cats"].values())
        if set(texts["cats"]) != CATEGORIES or len(texts["score"]) != SIZE + 1:
            errors.append(f"daily/{lang}: needs a name per category and a line per score")
        ids = []
        for n, day in enumerate(days):
            if len(day) != SIZE:
                errors.append(f"daily/{lang}: day {n} has {len(day)} questions")
            for q in day:
                ids.append(q["id"])
                values += [q["q"], q["story"], *q["options"]]
                if len(set(q["options"])) != OPTIONS or q["answer"] not in range(OPTIONS):
                    errors.append(f"daily/{lang}: {q['id']} needs {OPTIONS} different options and a valid answer")
                if q["cat"] not in CATEGORIES or not q["source"].startswith("https://") or not q["story"]:
                    errors.append(f"daily/{lang}: {q['id']} has a bad category, source or explanation")
        if len(ids) != len(set(ids)):
            errors.append(f"daily/{lang}: a question appears twice")
        errors += [f"daily/{lang}: dash used as punctuation: {v[:80]!r}" for v in values if dash.search(v)]
    return errors


def pill(src: Path, lang: str) -> str:
    """Home page pill. English has no daily quiz yet and keeps the link to this week's fresh questions."""
    if lang not in SLUGS:
        return ""
    return f'<a class="fresh" href="{path(lang)}">{html.escape(load(src, lang)[0]["home"])}</a>'


def render(shell: str, src: Path, lang: str, base: dict, key: re.Pattern) -> str:
    """Pass 1: generated values and the page's own texts into src/daily.html (shared strings come in pass 2)."""
    texts, days = load(src, lang)
    esc = topics.esc
    config = {
        "lang": lang, "epoch": EPOCH, "days": len(days), "events": EVENTS,
        "url": base["gen.site"].removeprefix("https://") + path(lang).rstrip("/"),
        "t": {k: v for k, v in texts.items() if not k.startswith("page.")},
    }
    langs = base["gen.langs"]
    links = {**langs, **{c: path(c) for c in SLUGS}}
    generated = {
        "gen.lang": lang,
        "gen.canonical": base["gen.site"] + path(lang),
        "gen.alternates": "\n".join(f'<link rel="alternate" hreflang="{c}" href="{base["gen.site"] + path(c)}">' for c in SLUGS),
        "gen.switcher": "".join(
            f'<a href="{links[c]}" hreflang="{c}" lang="{c}"' + (' aria-current="page"' if c == lang else "") + f">{c.upper()}</a>"
            for c in langs),
        "gen.home": langs[lang],
        "gen.hub": topics.hub(lang),
        "gen.config": json.dumps(config, ensure_ascii=False).replace("</", "<\\/"),
        **{k: v for k, v in base.items() if k in ("gen.fonts", "gen.store", "gen.store.id", "gen.footer")},
        **{k: esc(v) for k, v in texts.items() if k.startswith("page.")},
    }
    return key.sub(lambda m: generated.get(m.group(1), m.group(0)), shell)


def write_days(src: Path, out: Path, lang: str) -> None:
    target = out / path(lang).strip("/") / "d"
    target.mkdir(parents=True, exist_ok=True)
    for n, day in enumerate(load(src, lang)[1]):
        (target / f"{n}.json").write_text(json.dumps(day, ensure_ascii=False, separators=(",", ":")), "utf-8")
