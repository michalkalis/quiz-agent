"""Pure statistics for the #258 shadow report (standard library only).

Terms: ``b`` = only OpenAI correct, ``c`` = only Scribe correct, ``both``,
``neither``. The difference is OpenAI's lead = P(openai) - P(scribe).
"""

from __future__ import annotations

import math
from math import comb


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value: binomial(b+c, 1/2) on the discordant cells."""
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(comb(n, i) for i in range(min(b, c) + 1)) / 2**n
    return min(1.0, 2 * tail)


def paired_diff_ci(
    b: int, c: int, n: int, z: float = 1.96
) -> tuple[float, float, float] | None:
    """OpenAI's lead (b - c) / n with a Wald 95 % interval for paired proportions
    (variance from the discordant cells). ``None`` without pairs."""
    if n == 0:
        return None
    d = (b - c) / n
    se = math.sqrt(max(0.0, (b + c) - (b - c) ** 2 / n)) / n
    return d, d - z * se, d + z * se


def percentile(values: list[int], q: float) -> int | None:
    """Nearest-rank percentile; ``None`` for no values."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q * len(ordered)) - 1)]


def readiness(
    *, n: int, sk: int, en: int, discordant: int, lead_upper: float | None,
    scribe_empty_rate: float | None, openai_empty_rate: float | None,
) -> dict:  # fmt: skip
    """Checks against the plan's thresholds; ``ready`` only when all hold."""
    checks = {
        "paired_n>=1000": n >= 1000,
        "sk_n>=300": sk >= 300,
        "en_n>=300": en >= 300,
        "discordant>=30": discordant >= 30,
        "openai_lead_upper<2pp": lead_upper is not None and lead_upper < 0.02,
        "scribe_empty_not_worse": (
            scribe_empty_rate is not None
            and openai_empty_rate is not None
            and scribe_empty_rate <= openai_empty_rate
        ),
    }
    return {"checks": checks, "ready": all(checks.values())}
