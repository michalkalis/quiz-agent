"""Read-only App Store Connect sales snapshot: phased release, daily downloads/purchases, active subscriptions.

Runs in CI (asc-audit workflow). Needs a key with Sales or Admin role (ASC_API_KEY_*) and ASC_VENDOR_NUMBER
(App Store Connect > Payments and Financial Reports, top left). GET requests only.
"""

from __future__ import annotations

import csv
import datetime as dt
import gzip
import io
import json
import os
import sys
import time
from collections import defaultdict

import jwt
import requests

BASE = "https://api.appstoreconnect.apple.com/v1"
BUNDLE_ID = os.environ.get("ASC_AUDIT_BUNDLE_ID", "com.missinghue.hangs")
DAYS = int(os.environ.get("ASC_SALES_DAYS", "30"))
VENDOR = os.environ.get("ASC_VENDOR_NUMBER", "").strip()
SKIPPED: list[str] = []

# Apple product type identifiers (Sales and Trends reference)
UPDATES = {"7", "7F", "7T", "F7"}
REDOWNLOADS = {"3", "3F", "3T", "F3"}


def token() -> str:
    key = os.environ["ASC_API_KEY_CONTENT"]
    now = int(time.time())
    return jwt.encode(
        {"iss": os.environ["ASC_API_ISSUER_ID"], "iat": now, "exp": now + 1200, "aud": "appstoreconnect-v1"},
        key,
        algorithm="ES256",
        headers={"kid": os.environ["ASC_API_KEY_ID"]},
    )


HEADERS = {"Authorization": f"Bearer {token()}"}


def get(path: str, **params) -> dict:
    r = requests.get(BASE + path, headers=HEADERS, params=params, timeout=60)
    return r.json() if r.ok else {"_error": r.status_code, "_body": r.text[:300]}


def report(kind: str, subtype: str, version: str, day: dt.date) -> list[dict] | None:
    """One daily report as rows, or None when Apple has none for that day (404) or fails on it (noted in SKIPPED)."""
    params = {
        "filter[frequency]": "DAILY",
        "filter[reportType]": kind,
        "filter[reportSubType]": subtype,
        "filter[vendorNumber]": VENDOR,
        "filter[reportDate]": day.isoformat(),
        "filter[version]": version,
    }
    r = requests.get(BASE + "/salesReports", headers={**HEADERS, "Accept": "application/a-gzip"}, params=params, timeout=60)
    if r.status_code == 404:
        return None
    if not r.ok:  # Apple answers 500 for days it has not finished; one bad day must not sink the snapshot
        try:
            reason = r.json()["errors"][0].get("detail", "")
        except (ValueError, KeyError, IndexError):
            reason = r.text[:160]
        SKIPPED.append(f"{kind} {day}: HTTP {r.status_code} {reason[:200]}")
        return None
    return list(csv.DictReader(io.StringIO(gzip.decompress(r.content).decode()), delimiter="\t"))


def classify(product_type: str) -> str:
    if product_type.startswith(("IA", "FI")):
        return "purchases"
    if product_type in UPDATES:
        return "updates"
    if product_type in REDOWNLOADS:
        return "redownloads"
    return "downloads"


def num(value: str) -> float:
    try:
        return float(value or 0)
    except ValueError:
        return 0.0


def main() -> int:
    if not VENDOR:
        print("ASC_VENDOR_NUMBER is not set")
        return 1
    apps = get("/apps", **{"filter[bundleId]": BUNDLE_ID}).get("data", [])
    app = next((a for a in apps if a["attributes"]["bundleId"] == BUNDLE_ID), None)
    if not app:
        print(f"app {BUNDLE_ID} not found")
        return 1
    app_id, sku = app["id"], app["attributes"].get("sku")
    out: dict = {"app": app["attributes"]["name"]}

    live = get(f"/apps/{app_id}/appStoreVersions", limit=1, **{"filter[appStoreState]": "READY_FOR_SALE"}).get("data", [])
    if live:
        phased = get(f"/appStoreVersions/{live[0]['id']}/appStoreVersionPhasedRelease").get("data")
        out["liveVersion"] = live[0]["attributes"]["versionString"]
        out["phasedRelease"] = phased["attributes"] if phased else None

    days: dict[str, dict] = {}
    countries: dict[str, dict] = defaultdict(lambda: defaultdict(float))
    today = dt.date.today()
    for back in range(1, DAYS + 1):
        day = today - dt.timedelta(days=back)
        rows = report("SALES", "SUMMARY", "1_1", day)
        if rows is None:
            continue
        totals: dict = defaultdict(float)
        proceeds: dict = defaultdict(float)
        for row in rows:
            if row.get("Apple Identifier") != app_id and row.get("Parent Identifier") != sku:
                continue
            kind = classify(row.get("Product Type Identifier", ""))
            units = num(row.get("Units"))
            totals[kind] += units
            countries[row.get("Country Code", "?")][kind] += units
            if p := num(row.get("Developer Proceeds")) * units:
                proceeds[row.get("Currency of Proceeds", "?")] += p
        days[day.isoformat()] = {**{k: int(v) for k, v in totals.items()}, "proceeds": {k: round(v, 2) for k, v in proceeds.items()}}
    if not days:
        print("no sales report for any day:", SKIPPED[:5])
        return 1
    out["daily"] = days
    out["countries"] = {c: {k: int(v) for k, v in t.items()} for c, t in sorted(countries.items(), key=lambda kv: -kv[1]["downloads"])}

    # Until an account has had a subscriber, Apple refuses subscription reports with "Invalid vendor number".
    out["subscriptions"] = "no subscription report from Apple (see skipped)"
    for back in range(1, 6):  # the newest subscription snapshot Apple has published
        day = today - dt.timedelta(days=back)
        rows = report("SUBSCRIPTION", "SUMMARY", "1_4", day)
        if rows is None:
            continue
        subs: dict = defaultdict(float)
        for row in rows:
            if row.get("App Apple ID") != app_id:
                continue
            for col, value in row.items():
                if col.startswith("Active ") or col in ("Billing Retry", "Grace Period"):
                    subs[col] += num(value)
        out["subscriptions"] = {"date": day.isoformat(), **{k: int(v) for k, v in subs.items() if v}}
        break

    out["skipped"] = SKIPPED
    print("=== ASC SALES REPORT ===")
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
