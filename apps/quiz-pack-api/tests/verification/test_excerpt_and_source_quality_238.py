"""#238 — question QA gates: excerpt-in-source check (F2) and source quality (F3).

Why it matters: `source_excerpt` and `source_url` were the verifier model's own
output; nothing checked that the excerpt is on the page or that the page is a
kind of source we trust (forum, product page, dev host and listicle sources
all reached players).
"""

from __future__ import annotations

import pytest
from app.verification.excerpt_check import check_excerpt
from app.verification.source_quality import classify_source, host_list

SOURCE = (
    "Pohoda is a music festival in Trenčín, Slovakia. It was founded by Michal Kaščák "
    "and Mario Michna in 1997. Its third studio album, “Kiss All the Time. Disco, "
    "Occasionally” (2026), featured the singles “Aperture” — and “American Girls”."
)


def test_exact_excerpt_with_typographic_differences_is_found():
    # straight quotes, hyphen and no diacritics vs the page's curly quotes, dash, diacritics
    r = check_excerpt('founded by Michal Kascak and Mario Michna in 1997', SOURCE)
    assert r.found and r.score == 1.0
    assert check_excerpt('"Aperture" - and "American Girls"', SOURCE).found


def test_small_copy_edit_still_matches():
    assert check_excerpt("It was founded by Michal Kaščák and Mario Michna in 1997", SOURCE).found


def test_paraphrase_is_not_from_the_source():
    r = check_excerpt("Pohoda was established by two promoters at the end of the nineties", SOURCE)
    assert not r.found and r.score < 0.9


def test_number_changed_in_excerpt_is_caught():
    # the elephant defect pattern: a different number than the page carries
    page = "The trunk contains up to 150,000 separate muscle fascicles, with no bone and little fat."
    assert check_excerpt("contains up to 150,000 separate muscle fascicles", page).found
    assert not check_excerpt("contains up to 40,000 separate muscle units", page).found


def test_ellipsis_excerpt_needs_every_part():
    assert check_excerpt("It was founded by Michal Kaščák ... featured the singles", SOURCE).found
    assert not check_excerpt("It was founded by Michal Kaščák ... a festival held on the moon", SOURCE).found


def test_empty_source_never_matches():
    assert not check_excerpt("founded in 1997 by two people", "").found


@pytest.mark.parametrize(
    ("url", "verdict", "kind"),
    [
        ("https://hearth.com/talk/threads/when-is-wood-easiest-to-split.60293", "banned", "forum"),
        ("https://www.reddit.com/r/AskHistorians/comments/abc", "banned", "forum"),
        ("https://b2b-sk.vwr.com/store/product/33757365/null", "banned", "product_page"),
        ("https://paas-next.dev.bratislava.sk/en/zachytne-parkoviska", "banned", "dev_host"),
        ("http://localhost:8003/x", "banned", "dev_host"),
        ("https://ifunfact.com/surprising-facts-about-the-roman-empire", "banned", "listicle"),
        ("not a url", "banned", "no_host"),
        ("https://en.wikipedia.org/wiki/Elephant", "preferred", ""),
        ("https://www.britannica.com/one-good-fact/x", "preferred", ""),
        ("https://www.nps.gov/x", "preferred", ""),
        ("https://sita.sk/slovensko/clanok/1051592-korbace", "unknown", ""),
        # a dev-like word inside a normal host name is not a dev host
        ("https://www.developer-news.com/x", "unknown", ""),
    ],
)
def test_source_kind(url, verdict, kind):
    q = classify_source(url)
    assert (q.verdict, q.kind) == (verdict, kind)
    assert q.list_version == host_list()["version"]


def test_host_list_is_versioned_and_reviewable():
    data = host_list()
    assert data["version"] and set(data["banned"]) == {"forum", "product_page", "dev_host", "listicle"}
