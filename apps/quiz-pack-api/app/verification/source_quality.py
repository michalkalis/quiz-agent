"""#238 — question QA gates, F3 (source part): is the cited source a kind we trust?

Banned kinds (forum, product page / e-shop, dev or staging host, listicle) and
preferred kinds (encyclopedias, dictionaries, institutions, public bodies,
serious news) come from `source_hosts.json`, a versioned list reviewed by PR,
so a wrong verdict is visible and fixable instead of applying silently.
Anything else is `unknown`; classifying unknown hosts is a later plan step.

Deterministic, URL only, no network.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

HOSTS_FILE = Path(__file__).with_name("source_hosts.json")


@dataclass(frozen=True)
class SourceQuality:
    verdict: str  # "banned" | "preferred" | "unknown"
    kind: str = ""  # banned kind, e.g. "forum"; "" otherwise
    list_version: str = ""

    @property
    def banned(self) -> bool:
        return self.verdict == "banned"


@lru_cache(maxsize=1)
def host_list() -> dict:
    return json.loads(HOSTS_FILE.read_text())


def _host_matches(host: str, domains: list[str]) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)


def classify_source(url: str) -> SourceQuality:
    data = host_list()
    version = data["version"]
    parts = urlsplit(url or "")
    host = (parts.hostname or "").lower().removeprefix("www.")
    path = parts.path.lower()
    if not host:
        return SourceQuality("banned", "no_host", version)
    labels = set(host.split("."))
    for kind, rule in data["banned"].items():
        if _host_matches(host, rule.get("hosts", [])):
            return SourceQuality("banned", kind, version)
        if any(p in path for p in rule.get("path_patterns", [])):
            return SourceQuality("banned", kind, version)
        if labels & set(rule.get("host_labels", [])):
            return SourceQuality("banned", kind, version)
    preferred = data["preferred"]
    if _host_matches(host, preferred["hosts"]) or any(
        host.endswith(s) for s in preferred["suffixes"]
    ):
        return SourceQuality("preferred", "", version)
    return SourceQuality("unknown", "", version)
