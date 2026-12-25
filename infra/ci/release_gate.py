#!/usr/bin/env python3
"""May this iOS build be made? (CI: ios-release.yml, job "Release gate")

Founder 2026-12-25 (#266): strict checks guard App Store builds only, a beta
build stays light.

  App Store build  every check in STORE_CHECKS passed in this very run, so on the
                   exact commit being built; red, cancelled, skipped or absent = no
  beta build       only the iOS check counts, and it may be skipped on purpose

Input (env): STORE = the `store` input, NEEDS = toJSON(needs) of the gate job.
Exit 1 with one ::error:: line per check that stops the build.
"""

from __future__ import annotations

import json
import os
import sys

# Job id in ios-release.yml -> (name for people, how to get it green).
STORE_CHECKS = {
    "checks": (
        "Full iOS check",
        "fix the red part (unit tests, screen snapshots, UI tests or API models)",
    ),
    "backend-checks": (
        "Backend CI gate",
        "fix the red backend suite",
    ),
    "security-checks": (
        "Security scan",
        "update the vulnerable library (or list the advisory with a reason in "
        "infra/ci/pip-audit-ignore.txt), or remove the leaked secret and revoke it",
    ),
}


def problems(store: bool, results: dict[str, str]) -> list[str]:
    """Why the build must not be made; empty = go."""
    if not store:
        result = results.get("checks", "missing")
        if result in ("success", "skipped"):
            return []
        return [f"{STORE_CHECKS['checks'][0]} did not pass ({result})."]
    return [
        f"App Store build refused: {name} is not green on this commit "
        f"({results.get(job, 'missing')}). To get it green: {fix}, merge the fix, "
        "then start the release again."
        for job, (name, fix) in STORE_CHECKS.items()
        if results.get(job) != "success"
    ]


def main() -> int:
    store = os.environ.get("STORE", "")
    if store not in ("true", "false"):
        print(f"::error::STORE must be true or false, got {store!r}")
        return 1
    needs = json.loads(os.environ["NEEDS"])
    results = {job: need["result"] for job, need in needs.items()}
    print(f"{'App Store' if store == 'true' else 'Beta'} build, checks: {results}")
    found = problems(store == "true", results)
    for problem in found:
        print(f"::error::{problem}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
