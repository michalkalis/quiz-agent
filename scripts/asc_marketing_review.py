"""App Review for the custom product pages and the In-App Event (#220 — App Store listing).

Steps of asc_store_upload.py:
  marketing-review     the page versions and the events that are ready go to App Review in their own submission,
                       never into one holding an app version. Apple allows, per platform, one submission with an
                       app version plus one with items only under review at the same time:
                       https://developer.apple.com/help/app-store-connect/manage-submissions-to-app-review/overview-of-submitting-for-review
                       Idempotent: reuses the open (unsubmitted) items-only submission, skips items already in it.
  custom-pages-review  the same for the pages alone (takes the events out of the open submission if they are there).
  marketing-status     read only, also without --apply: the newest review submissions with their items, and the
                       state of every page version and of each event.

What a submission holds is read from its items. `appStoreVersionForReview` is no test: a submission without an
app version is reviewed together with the platform's latest version (same help page), so it points at a
version there too (the misread of 2026-12-02 that left the pages unsubmitted).
"""

from __future__ import annotations

from collections import Counter
from types import ModuleType

from asc_marketing import latest_page_version
from asc_marketing_content import load

SUBMITTABLE = {"PREPARE_FOR_SUBMISSION", "REJECTED", "DRAFT"}  # READY_FOR_REVIEW = already in a draft submission
BUSY = {"WAITING_FOR_REVIEW", "IN_REVIEW", "UNRESOLVED_ISSUES"}
ITEM_RELS = ("appStoreVersion", "appCustomProductPageVersion", "appEvent")


def submission_items(up: ModuleType, rs_id: str) -> list[tuple[str, str, str, str]] | None:
    """(relationship, related id, item id, item state) per item; None when Apple does not answer."""
    res = up.get(f"/reviewSubmissions/{rs_id}/items", include=",".join(ITEM_RELS), limit=200)
    if "_error" in res:
        return None
    out = []
    for item in res.get("data", []):
        linked = [(rel, v["data"]["id"]) for rel, v in item.get("relationships", {}).items() if isinstance((v or {}).get("data"), dict)]
        rel, rid = linked[0] if linked else ("unknown", "?")
        out.append((rel, rid, item["id"], item.get("attributes", {}).get("state")))
    return out


def classify(up: ModuleType, sub: dict) -> tuple[bool, list, str]:
    """(holds an app version, its items, why), decided by the items alone."""
    items = submission_items(up, sub["id"])
    if items is None:
        return True, [], "items unreadable, treated as holding an app version"
    if versions := [x for x in items if x[0] == "appStoreVersion"]:
        return True, items, f"holds app version {versions[0][1]}"
    kinds = Counter(x[0] for x in items if x[3] != "REMOVED")
    return False, items, "items only: " + (", ".join(f"{n} {k}" for k, n in kinds.items()) or "empty")


def marketing_items(up: ModuleType, app_id: str, content: dict) -> tuple[list, tuple]:
    """([(label, relationship, type, id, state)] per page, the same per event)."""
    pages = {p["attributes"]["name"]: p for p in up.all_pages(f"/apps/{app_id}/appCustomProductPages", limit=200)}
    out = []
    for page in content["custom_pages"]:
        ver = latest_page_version(up, pages[page["name"]]["id"]) if page["name"] in pages else None
        state = ver["attributes"]["state"] if ver else "missing (run custom-pages first)"
        out.append((f"page {page['name']}", "appCustomProductPageVersion", "appCustomProductPageVersions", ver and ver["id"], state))
    have = {e["attributes"].get("referenceName"): e for e in up.all_pages(f"/apps/{app_id}/appEvents", limit=200)}
    events = []
    for ev in content["events"]:
        event = have.get(ev["reference_name"])
        state = event["attributes"].get("eventState") if event else "missing (run event first)"
        events.append((f"event {ev['reference_name']}", "appEvent", "appEvents", event and event["id"], state))
    return out, events


def submit_items(up: ModuleType, app_id: str, with_event: bool) -> None:
    """Reuse the open items-only submission (skipping what is already in it), add what is ready, submit.
    A rerun after a failed run picks up where it stopped."""
    pages, events = marketing_items(up, app_id, load(up.FL))
    wanted = pages + (events if with_event else [])
    subs = up.get("/reviewSubmissions", **{"filter[app]": app_id, "filter[platform]": "IOS",
                  "filter[state]": ",".join(sorted(BUSY | {"READY_FOR_REVIEW"}))}).get("data", [])
    items_only = []
    for s in subs:
        has_version, items, why = classify(up, s)
        print(f"  submission {s['id']}: {s['attributes']['state']}; {why}{', not touched' if has_version else ''}")
        items_only += [] if has_version else [(s, items)]
    busy = next((s for s, _ in items_only if s["attributes"]["state"] in BUSY), None)
    ids = {w[3] for w in wanted} | {e[3] for e in events}
    drafts = [(s, items) for s, items in items_only if s["attributes"]["state"] == "READY_FOR_REVIEW"]
    draft, items = next((d for d in drafts if any(x[1] in ids for x in d[1])), drafts[0] if drafts else (None, []))
    have = {rid: iid for _, rid, iid, st in items if st != "REMOVED"}
    for event in [] if with_event else events:  # pages only: an event leaves the open submission, it stays a draft itself
        if event[3] in have:
            up.send("DELETE", f"/reviewSubmissionItems/{have.pop(event[3])}")
    todo = []
    for label, rel, kind, item_id, state in wanted:
        if item_id in have:
            print(f"  {label}: {state}, already in submission {draft['id']}")
        elif state in SUBMITTABLE:
            print(f"  {label}: {state}, adding")
            todo.append((label, rel, kind, item_id))
        else:
            print(f"  {label}: {state}, not added")
    if not todo and not have:
        print("  nothing to submit")
        return
    wait = (f"submission {busy['id']} without an app version is {busy['attributes']['state']}, and Apple takes one such "
            "per platform at a time; run this step again once that review is done") if busy else ""
    if busy and not draft:
        raise SystemExit(f"  !! nothing written: {wait}")
    if busy:
        print(f"  note: {wait}; trying anyway, Apple decides")
    rs_id = draft["id"] if draft else (up.send("POST", "/reviewSubmissions", {"data": {"type": "reviewSubmissions", "attributes": {"platform": "IOS"},
                                       "relationships": {"app": {"data": {"type": "apps", "id": app_id}}}}}).get("data") or {}).get("id", "<new>")
    for label, rel, kind, item_id in todo:
        try:
            up.send("POST", "/reviewSubmissionItems", {"data": {"type": "reviewSubmissionItems", "relationships": {
                "reviewSubmission": {"data": {"type": "reviewSubmissions", "id": rs_id}}, rel: {"data": {"type": kind, "id": item_id}}}}})
        except up.ApiError:
            hint = " Fix it (errors above) and rerun marketing-review, or run custom-pages-review to send the pages alone." if rel == "appEvent" else ""
            raise SystemExit(f"  !! Apple refused {label}; submission {rs_id} stays open and unsubmitted.{hint}") from None
    try:
        up.send("PATCH", f"/reviewSubmissions/{rs_id}", {"data": {"type": "reviewSubmissions", "id": rs_id, "attributes": {"submitted": True}}})
    except up.ApiError:
        raise SystemExit(f"  !! Apple refused to submit {rs_id} (errors above); it stays open with its items. "
                         + (f"Most likely {wait}." if busy else "Fix what the errors name and run this step again.")) from None


def step_marketing_review(up: ModuleType, app_id: str) -> None:
    print("marketing-review")
    submit_items(up, app_id, with_event=True)


def step_custom_pages_review(up: ModuleType, app_id: str) -> None:
    """The pages without the event, so a refused event does not hold them back."""
    print("custom-pages-review")
    submit_items(up, app_id, with_event=False)


def step_marketing_status(up: ModuleType, app_id: str, newest: int = 10) -> None:
    """Read only: review submissions of the app (any state, unsubmitted first, then newest), items, page and event states."""
    print("marketing-status (read only)")
    subs = up.get("/reviewSubmissions", include="appStoreVersionForReview", limit=200,
                  **{"filter[app]": app_id, "filter[platform]": "IOS"}).get("data", [])
    subs.sort(key=lambda s: s["attributes"].get("submittedDate") or "9999", reverse=True)
    for s in subs[:newest]:
        a = s["attributes"]
        version = ((s.get("relationships", {}).get("appStoreVersionForReview") or {}).get("data") or {}).get("id")
        _, items, why = classify(up, s)
        print(f"  submission {s['id']}: {a.get('state')}, submitted {a.get('submittedDate') or 'not yet'}; {why}; "
              f"appStoreVersionForReview {version or 'none'}")
        for rel, rid, iid, state in items:
            print(f"    {rel} {rid}: item {iid} {state}")
    pages, events = marketing_items(up, app_id, load(up.FL))
    for label, _, _, item_id, state in [*pages, *events]:
        print(f"  {label} ({item_id}): {state}")
    for p in up.all_pages(f"/apps/{app_id}/appCustomProductPages", limit=200):
        print(f"  link {p['attributes'].get('name')}: {p['attributes'].get('url') or 'none yet'}")
