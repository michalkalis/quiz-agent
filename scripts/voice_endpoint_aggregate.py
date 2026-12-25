#!/usr/bin/env python3
"""#262 — aggregate the per-clip results of RealRecordingReplayTests.

Input: results.json written by the opt-in replay test (a PRIVATE folder, never
the repo). Output: aggregate numbers only, as markdown on stdout; the worst
premature stops (clip ids) go to <results dir>/worst_premature.txt, also private.

    python3 scripts/voice_endpoint_aggregate.py ~/.cache/trubbo-voice-samples/replay/results.json
"""

import json
import statistics
import sys
from pathlib import Path

PREMATURE_MS = 300
LIMIT_AFTER_FIRST_MS = 5000  # #1215: answer sent at most 5 s after the first word


def pct(values, q):
    if not values:
        return None
    values = sorted(values)
    return values[min(len(values) - 1, int(round(q * (len(values) - 1))))]


def fmt(v):
    return "-" if v is None else f"{v:.0f}"


def effective_stop(row, key, limited):
    v = row[key]
    stop = v.get("stopMs")
    if limited and v.get("firstSpeechMs") is not None:
        cap = v["firstSpeechMs"] + LIMIT_AFTER_FIRST_MS
        if cap < row["clipMs"] and (stop is None or cap < stop):
            return cap
    return stop


def stats(rows, key, limited=False):
    n = len(rows)
    stops = [(r, effective_stop(r, key, limited)) for r in rows]
    stopped = [(r, s) for r, s in stops if s is not None]
    deltas = [s - r["lastSpeechEndMs"] for r, s in stopped if r.get("lastSpeechEndMs") is not None]
    premature = [
        (r, r["lastSpeechEndMs"] - s)
        for r, s in stopped
        if r.get("lastSpeechEndMs") is not None and s < r["lastSpeechEndMs"] - PREMATURE_MS
    ]
    return {
        "n": n,
        "stopped": len(stopped),
        "never": n - len(stopped),
        "median": pct(deltas, 0.5),
        "p90": pct(deltas, 0.9),
        "premature": len(premature),
        "premature_rows": premature,
    }


VARIANTS = [
    ("energy, before #1215 (no steady-noise rule)", "energyOldRule", False),
    ("energy, now (steady-noise rule)", "energyNow", False),
    ("energy, now + 5 s limit after first word", "energyNow", True),
    ("neural (Silero)", "neural", False),
    ("neural + 5 s limit after first word", "neural", True),
]


def is_car_bt(r):
    return str(r.get("outputPort", "")).startswith("Bluetooth") or str(r.get("inputPort", "")).startswith("Bluetooth")


def table(title, rows):
    print(f"\n### {title} ({len(rows)} clips)\n")
    print("| variant | stops before clip end | never stops | median stop - last word (ms) | p90 (ms) | premature (>300 ms early) |")
    print("|---|---|---|---|---|---|")
    for name, key, limited in VARIANTS:
        s = stats(rows, key, limited)
        share = f"{100 * s['stopped'] / s['n']:.0f}% ({s['stopped']})" if s["n"] else "-"
        print(f"| {name} | {share} | {s['never']} | {fmt(s['median'])} | {fmt(s['p90'])} | {s['premature']} |")


def main():
    path = Path(sys.argv[1])
    rows = json.loads(path.read_text())
    table("All", rows)
    table("Car Bluetooth route", [r for r in rows if is_car_bt(r)])
    table("Other routes", [r for r in rows if not is_car_bt(r)])
    table("Voice processing on", [r for r in rows if r.get("voiceProcessing") is True])
    table("Voice processing off", [r for r in rows if r.get("voiceProcessing") is False])

    # clips the app recorded to its cap or near it (sidecar: no promptly-ended answer)
    capped = [r for r in rows if r.get("durationMs", 0) >= r["clipMs"] - 100 and r["clipMs"] >= 7500]
    table("Clips that hit the old cap on device (>= 7.5 s)", capped)
    capped_ids = {r["id"] for r in capped}
    normal = [r for r in rows if r["id"] not in capped_ids]
    table("Clips the app ended itself (< 7.5 s): premature = possible cut-off answer", normal)

    # sanity: does the replay reproduce the on-device first-speech time (old rule = on-device logic)?
    diffs = [
        abs(r["energyOldRule"]["firstSpeechMs"] - r["firstSpeechMs"])
        for r in rows
        if r.get("firstSpeechMs") is not None and r["energyOldRule"].get("firstSpeechMs") is not None
    ]
    print("\n### Sanity: replay first speech vs on-device firstSpeechMs (energy, old rule)\n")
    if diffs:
        within = sum(d <= 200 for d in diffs)
        print(f"{len(diffs)} clips with both; median |diff| {statistics.median(diffs):.0f} ms, p90 {pct(diffs, 0.9):.0f} ms, within 200 ms: {100 * within / len(diffs):.0f}%")
    both = sum(1 for r in rows if r.get("firstSpeechMs") is not None)
    heard = sum(1 for r in rows if r["energyOldRule"].get("firstSpeechMs") is not None)
    print(f"on-device heard speech in {both} clips, replay in {heard}")

    # on-device reference: how long the app waited after the last word
    waits = [r["durationMs"] - r["lastSpeechEndMs"] for r in rows if r.get("lastSpeechEndMs") is not None and r.get("durationMs")]
    print(f"\nOn-device reference: median recording end - last word {fmt(pct(waits, 0.5))} ms, p90 {fmt(pct(waits, 0.9))} ms ({len(waits)} clips)")

    worst = sorted(stats(normal, "energyNow", True)["premature_rows"], key=lambda x: -x[1])[:10]
    (path.parent / "worst_premature.txt").write_text("\n".join(f"{r['id']}\t{ms} ms early" for r, ms in worst) + "\n")


main()
