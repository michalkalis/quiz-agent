"""Custom product pages, the In-App Event and their App Review submission (#220 — App Store listing).

Steps of asc_store_upload.py; content in apps/ios-app/Hangs/fastlane/store_marketing.json, screenshots in
screenshots/<language>/, event images in app_event/. Dry run unless --apply, like every step there.

  custom-pages      each page by name: promotional text per locale and the 6.9" iPhone screenshot set in the
                    committed order. A page waiting for or in review is left alone; an approved page that
                    differs gets a new version (its URL stays).
  event             each In-App Event by reference name: badge, purpose, purchase requirement, schedule for
                    every territory where the app is available, texts per locale, card and details image
                    (one per language when the path has {lang}). An event in review is left alone,
                    the others still sync.
  marketing-review, custom-pages-review, marketing-status: see asc_marketing_review.py.

Helpers come from asc_store_upload, passed in as `up` (that module is usually `__main__`, see asc_iap_mirror).
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType

import requests
from asc_marketing_content import (
    check,
    image_path,
    lang,
    load,
    md5,
    publish_start,
    stamp,
    when,
)

DISPLAY = "APP_IPHONE_67"  # the 6.9" iPhone set (1320x2868), as in the listing's screenshots step
PAGE_EDITABLE = {"PREPARE_FOR_SUBMISSION", "READY_FOR_REVIEW", "REJECTED"}
PAGE_IN_REVIEW = {"WAITING_FOR_REVIEW", "IN_REVIEW"}
EVENT_EDITABLE = {"DRAFT", "READY_FOR_REVIEW", "REJECTED"}


def checked(up: ModuleType) -> dict:
    content = load(up.FL)
    if problems := check(content, up.FL, up.LOCALES):
        raise SystemExit("  !! " + "\n  !! ".join(problems))
    return content


def upload(up: ModuleType, res_type: str, attrs: dict, rel: dict, path: Path, commit: dict) -> None:
    """Reserve, upload the parts, commit: Apple's asset upload for screenshots and event images."""
    data = path.read_bytes()
    res = up.send("POST", f"/{res_type}", {"data": {"type": res_type, "attributes": {"fileName": attrs.pop("fileName", path.name),
                                                                                     "fileSize": len(data), **attrs}, "relationships": rel}})
    if not up.APPLY:
        return
    for op in res["data"]["attributes"]["uploadOperations"]:
        hdrs = {h["name"]: h["value"] for h in op.get("requestHeaders", [])}
        requests.request(op["method"], op["url"], headers=hdrs, data=data[op["offset"]: op["offset"] + op["length"]], timeout=120).raise_for_status()
    sid = res["data"]["id"]
    up.send("PATCH", f"/{res_type}/{sid}", {"data": {"type": res_type, "id": sid, "attributes": {"uploaded": True, **commit}}})


# --- custom product pages ---------------------------------------------------------------------------------

def latest_page_version(up: ModuleType, page_id: str) -> dict | None:
    vers = up.all_pages(f"/appCustomProductPages/{page_id}/appCustomProductPageVersions", limit=50)
    return max(vers, key=lambda v: int(v["attributes"].get("version") or 0), default=None)


def page_state(up: ModuleType, ver_id: str) -> dict[str, dict]:
    """{locale: {loc, promo, set_id, shots: [(fileName, checksum)], shot_ids}} of a page version."""
    out = {}
    for loc in up.all_pages(f"/appCustomProductPageVersions/{ver_id}/appCustomProductPageLocalizations", limit=50):
        res = up.get(f"/appCustomProductPageLocalizations/{loc['id']}/appScreenshotSets", include="appScreenshots",
                     **{"filter[screenshotDisplayType]": DISPLAY, "limit[appScreenshots]": 50})
        shots = {i["id"]: i["attributes"] for i in res.get("included", []) if i["type"] == "appScreenshots"}
        s = next(iter(res.get("data", [])), None)
        ids = [x["id"] for x in (s or {}).get("relationships", {}).get("appScreenshots", {}).get("data", [])]
        out[loc["attributes"]["locale"]] = {"loc": loc, "promo": loc["attributes"].get("promotionalText"), "set_id": s and s["id"],
                                            "shots": [(shots.get(i, {}).get("fileName"), shots.get(i, {}).get("sourceFileChecksum")) for i in ids],
                                            "shot_ids": ids}
    return out


def wanted_shots(up: ModuleType, page: dict, locale: str) -> list[tuple[str, str]]:
    return [(n, md5(up.FL / "screenshots" / lang(locale) / n)) for n in page["screenshots"]]


def page_diff(up: ModuleType, page: dict, state: dict) -> list[str]:
    out = []
    for loc in up.LOCALES:
        cur = state.get(loc)
        if not cur or cur["promo"] != page["promotional_text"][lang(loc)]:
            out.append(f"{loc} text")
        if not cur or cur["shots"] != wanted_shots(up, page, loc):
            out.append(f"{loc} screenshots")
    return out


def sync_page_version(up: ModuleType, page: dict, ver_id: str, state: dict) -> None:
    for loc in up.LOCALES:
        cur, promo = state.get(loc), page["promotional_text"][lang(loc)]
        if cur is None:
            res = up.send("POST", "/appCustomProductPageLocalizations", {"data": {"type": "appCustomProductPageLocalizations",
                          "attributes": {"locale": loc, "promotionalText": promo}, "relationships": {
                              "appCustomProductPageVersion": {"data": {"type": "appCustomProductPageVersions", "id": ver_id}}}}})
            cur = {"loc": res.get("data") or {"id": f"<new {loc}>"}, "promo": promo, "set_id": None, "shots": [], "shot_ids": []}
        elif cur["promo"] != promo:
            lid = cur["loc"]["id"]
            up.send("PATCH", f"/appCustomProductPageLocalizations/{lid}", {"data": {"type": "appCustomProductPageLocalizations", "id": lid,
                                                                                     "attributes": {"promotionalText": promo}}})
        want = wanted_shots(up, page, loc)
        if cur["shots"] == want:
            continue
        set_id = cur["set_id"]
        if set_id:  # replace the whole set so order and content match the repo
            for sid in cur["shot_ids"]:
                up.send("DELETE", f"/appScreenshots/{sid}")
        else:
            res = up.send("POST", "/appScreenshotSets", {"data": {"type": "appScreenshotSets", "attributes": {"screenshotDisplayType": DISPLAY},
                          "relationships": {"appCustomProductPageLocalization": {"data": {"type": "appCustomProductPageLocalizations", "id": cur["loc"]["id"]}}}}})
            set_id = (res.get("data") or {}).get("id", "<new set>")
        for name, checksum in want:
            upload(up, "appScreenshots", {}, {"appScreenshotSet": {"data": {"type": "appScreenshotSets", "id": set_id}}},
                   up.FL / "screenshots" / lang(loc) / name, {"sourceFileChecksum": checksum})


def create_page(up: ModuleType, app_id: str, page: dict) -> dict:
    """A page is created together with its first version and the localizations (inline resources)."""
    locs = [{"type": "appCustomProductPageLocalizations", "id": f"${{loc-{loc}}}",
             "attributes": {"locale": loc, "promotionalText": page["promotional_text"][lang(loc)]}} for loc in up.LOCALES]
    version = {"type": "appCustomProductPageVersions", "id": "${version}", **link_attrs(page),
               "relationships": {"appCustomProductPageLocalizations": {"data": [{"type": x["type"], "id": x["id"]} for x in locs]}}}
    return up.send("POST", "/appCustomProductPages", {"data": {"type": "appCustomProductPages", "attributes": {"name": page["name"]},
                   "relationships": {"app": {"data": {"type": "apps", "id": app_id}},
                                     "appCustomProductPageVersions": {"data": [{"type": version["type"], "id": version["id"]}]}}},
                   "included": [version, *locs]})


def link_attrs(page: dict) -> dict:
    return {"attributes": {"deepLink": page["deep_link"]}} if page["deep_link"] else {}


def step_custom_pages(up: ModuleType, app_id: str) -> None:
    print("custom-pages")
    content = checked(up)
    have = {p["attributes"]["name"]: p for p in up.all_pages(f"/apps/{app_id}/appCustomProductPages", limit=200)}
    for page in content["custom_pages"]:
        cur = have.get(page["name"])
        ver = latest_page_version(up, cur["id"]) if cur else None
        state = ver["attributes"]["state"] if ver else "none"
        print(f"  {page['name']}: {'version ' + state if cur else 'new page'}")
        if state in PAGE_IN_REVIEW:
            continue
        if not cur:
            res = create_page(up, app_id, page)
            if not up.APPLY:  # dry run: the new localizations carry the texts, show the screenshot uploads
                sync_page_version(up, page, "<new>", {loc: {"loc": {"id": f"<new {loc}>"}, "promo": page["promotional_text"][lang(loc)],
                                                           "set_id": None, "shots": [], "shot_ids": []} for loc in up.LOCALES})
                continue
            ver = latest_page_version(up, res["data"]["id"])
        elif state not in PAGE_EDITABLE:  # approved: a change goes through a new version, the URL stays
            approved = page_state(up, ver["id"])
            if not (diff := page_diff(up, page, approved)):
                continue
            print(f"  {page['name']}: changed ({', '.join(diff)}), opening a new version")
            res = up.send("POST", "/appCustomProductPageVersions", {"data": {"type": "appCustomProductPageVersions", **link_attrs(page),
                          "relationships": {"appCustomProductPage": {"data": {"type": "appCustomProductPages", "id": cur["id"]}}}}})
            if not up.APPLY:  # dry run: assume the new version starts as a copy of the approved one
                sync_page_version(up, page, "<new>", approved)
                continue
            ver = res["data"]
        elif page["deep_link"] and ver["attributes"].get("deepLink") != page["deep_link"]:
            up.send("PATCH", f"/appCustomProductPageVersions/{ver['id']}", {"data": {"type": "appCustomProductPageVersions", "id": ver["id"],
                                                                                     **link_attrs(page)}})
        sync_page_version(up, page, ver["id"], page_state(up, ver["id"]))


# --- in-app event -------------------------------------------------------------------------------------------

def app_territories(up: ModuleType, app_id: str) -> list[str]:
    av = up.get(f"/apps/{app_id}/appAvailabilityV2")
    if "_error" in av or not av.get("data"):
        raise SystemExit(f"  !! app availability: {av}")
    rows = up.all_pages(f"{up.V2}/appAvailabilities/{av['data']['id']}/territoryAvailabilities", limit=200, include="territory")
    return sorted(r["relationships"]["territory"]["data"]["id"] for r in rows if r["attributes"].get("available"))


def event_attrs(up: ModuleType, app_id: str, ev: dict, now: datetime) -> dict:
    primary = up.get(f"/apps/{app_id}")["data"]["attributes"]["primaryLocale"]
    schedule = {"territories": app_territories(up, app_id), "publishStart": stamp(publish_start(ev, now)),
                "eventStart": stamp(when(ev["event_start"])), "eventEnd": stamp(when(ev["event_end"]))}
    attrs = {"referenceName": ev["reference_name"], "badge": ev["badge"], "deepLink": ev["deep_link"], "purchaseRequirement": ev["purchase_requirement"],
             "primaryLocale": primary, "priority": ev["priority"], "purpose": ev["purpose"], "territorySchedules": [schedule]}
    return {k: v for k, v in attrs.items() if v is not None}


def schedule_same(cur: list[dict] | None, want: list[dict]) -> bool:
    """Same territories and times; a publish start that is already earlier counts as the same ('earliest')."""
    if not cur or len(cur) != 1:
        return False
    c, w = cur[0], want[0]
    return (set(c.get("territories") or []) == set(w["territories"]) and when(c["eventStart"]) == when(w["eventStart"])
            and when(c["eventEnd"]) == when(w["eventEnd"]) and when(c["publishStart"]) <= when(w["publishStart"]))


def event_diff(cur: dict, want: dict) -> dict:
    diff = {k: v for k, v in want.items() if k != "territorySchedules" and cur.get(k) != v}
    if not schedule_same(cur.get("territorySchedules"), want["territorySchedules"]):
        diff["territorySchedules"] = want["territorySchedules"]
    return diff


def sync_event_images(up: ModuleType, ev: dict, loc_id: str, locale: str) -> None:
    """Card and details image per localization; the file name carries the content hash, so a match means no upload."""
    have = up.get(f"/appEventLocalizations/{loc_id}/appEventScreenshots").get("data", []) if not loc_id.startswith("<") else []
    for key, kind in (("card_image", "EVENT_CARD"), ("details_image", "EVENT_DETAILS_PAGE")):
        path = image_path(up.FL, ev, key, lang(locale))
        name = f"{path.stem}-{md5(path)[:8]}{path.suffix}"
        cur = next((s for s in have if s["attributes"].get("appEventAssetType") == kind), None)
        if cur and cur["attributes"].get("fileName") == name and (cur["attributes"].get("assetDeliveryState") or {}).get("state") == "COMPLETE":
            continue
        if cur:
            up.send("DELETE", f"/appEventScreenshots/{cur['id']}")
        upload(up, "appEventScreenshots", {"fileName": name, "appEventAssetType": kind},
               {"appEventLocalization": {"data": {"type": "appEventLocalizations", "id": loc_id}}}, path, {})


def step_event(up: ModuleType, app_id: str, now: datetime | None = None) -> None:
    print("event")
    events = checked(up)["events"]
    now = now or datetime.now(UTC)
    have = up.all_pages(f"/apps/{app_id}/appEvents", limit=200)
    for ev in events:
        sync_event(up, app_id, ev, next((e for e in have if e["attributes"].get("referenceName") == ev["reference_name"]), None), now)


def sync_event(up: ModuleType, app_id: str, ev: dict, cur: dict | None, now: datetime) -> None:
    want = event_attrs(up, app_id, ev, now)
    if not cur:
        if when(ev["event_start"]) <= now:
            raise SystemExit(f"  !! {ev['reference_name']}: the start {ev['event_start']} is past; Apple takes future dates only")
        res = up.send("POST", "/appEvents", {"data": {"type": "appEvents", "attributes": want,
                                                      "relationships": {"app": {"data": {"type": "apps", "id": app_id}}}}})
        ev_id, locs = (res.get("data") or {}).get("id", "<new>"), []
    else:
        ev_id, state = cur["id"], cur["attributes"].get("eventState")
        print(f"  {ev['reference_name']}: {state}")
        diff = event_diff(cur["attributes"], want)
        if diff and state not in EVENT_EDITABLE:
            print(f"  not editable while {state} (remove it from review in App Store Connect first): {sorted(diff)}")
            return
        if diff:
            up.send("PATCH", f"/appEvents/{ev_id}", {"data": {"type": "appEvents", "id": ev_id, "attributes": diff}})
        locs = up.all_pages(f"/appEvents/{ev_id}/localizations", limit=50)
    for loc in up.LOCALES:
        t = ev["texts"][lang(loc)]
        up.upsert("appEventLocalizations", locs, loc, {"name": t["name"], "shortDescription": t["short"], "longDescription": t["long"]},
                  ("appEvent", "appEvents", ev_id))
    if up.APPLY:
        locs = up.all_pages(f"/appEvents/{ev_id}/localizations", limit=50)
    ids = {loc["attributes"]["locale"]: loc["id"] for loc in locs}
    for loc in up.LOCALES:
        sync_event_images(up, ev, ids.get(loc, f"<new {loc}>"), loc)
