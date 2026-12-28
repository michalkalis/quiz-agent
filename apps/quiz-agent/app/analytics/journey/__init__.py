"""The player journey report (#268 — deep analytics): first open → first quiz → return → purchase.

``load`` reads aggregates from Postgres, ``metrics`` turns them into numbers
(pure functions, no database), ``render`` writes one self-contained HTML page.
Run it with ``scripts/player_journey_report.py``.
"""
