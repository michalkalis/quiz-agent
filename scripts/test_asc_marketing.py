"""Why these checks matter (#220 — App Store listing): custom product pages and the In-App Events go out
to the public App Store, and the script that pushes them may only run as a GitHub workflow with the API
key, so a mistake shows up late: Apple refuses an over-long text or a 32-day event only on upload or in
review, and an idempotency bug would re-upload screenshots or reopen an approved page on every run.
The review step must never add marketing items to the submission holding an app version (1.3 waits
for review): Apple allows one app-version submission plus one items-only submission per platform.
Run: python3 -m unittest scripts/test_asc_marketing.py   (needs `requests`, nothing else)
"""

import contextlib
import io
import json
import re
import sys
import types
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
# asc_audit signs a token from the ASC_API_* secrets at import; the tests never talk to Apple.
fake_audit = types.ModuleType("asc_audit")
fake_audit.BASE, fake_audit.BUNDLE_ID, fake_audit.HEADERS, fake_audit.VERSIONS = "https://asc.test/v1", "com.missinghue.hangs", {}, {}
for name in ("exact_bundle", "get", "latest_version", "prices_with_points", "version_localizations"):
    setattr(fake_audit, name, lambda *a, **k: {})
sys.modules.setdefault("asc_audit", fake_audit)

import asc_marketing as m
import asc_marketing_content as c
import asc_marketing_review as r
import asc_store_upload as up

CONTENT = c.load(up.FL)
DAILY, TOGETHER = CONTENT["events"]  # the daily challenge (live) and "Play together over the holidays" (#265)
NOW = datetime(2026, 12, 2, 10, 30, tzinfo=UTC)


class FakeASC:
    """GET answers by path; every write is recorded. Dry run (up.APPLY False), like the workflow's default."""

    def __init__(self, refuse=lambda method, path, body: False):
        self.routes, self.writes, self.refuse = {}, [], refuse

    def get(self, path, **params):
        return self.routes.get(path, {"data": []})

    def send(self, method, path, body=None):
        self.writes.append((method, path, body))
        if self.refuse(method, path, body):
            raise up.ApiError(1)
        return {}

    def __enter__(self):
        self._saved = up.get, up.send, up.APPLY
        up.get, up.send, up.APPLY = self.get, self.send, False
        return self

    def __exit__(self, *exc):
        up.get, up.send, up.APPLY = self._saved

    def posts(self, path):
        return [b for meth, p, b in self.writes if meth == "POST" and p == path]


def install_page(asc, page, state="APPROVED", promo=None, order=None):
    """A page in ASC whose version matches the repo (or not, via promo/order)."""
    pid = f"p-{page['name']}"
    asc.routes["/apps/app/appCustomProductPages"] = {"data": asc.routes.get("/apps/app/appCustomProductPages", {"data": []})["data"]
                                                      + [{"id": pid, "attributes": {"name": page["name"]}}]}
    asc.routes[f"/appCustomProductPages/{pid}/appCustomProductPageVersions"] = {"data": [{"id": f"v-{pid}", "attributes": {"version": "1", "state": state}}]}
    locs = []
    for loc in up.LOCALES:
        lid = f"l-{pid}-{loc}"
        locs.append({"id": lid, "attributes": {"locale": loc, "promotionalText": promo or page["promotional_text"][c.lang(loc)]}})
        shots = m.wanted_shots(up, page, loc)
        shots = [shots[i] for i in order] if order else shots
        asc.routes[f"/appCustomProductPageLocalizations/{lid}/appScreenshotSets"] = {
            "data": [{"id": f"s-{lid}", "relationships": {"appScreenshots": {"data": [{"id": f"x-{lid}-{n}"} for n, _ in shots]}}}],
            "included": [{"type": "appScreenshots", "id": f"x-{lid}-{n}", "attributes": {"fileName": n, "sourceFileChecksum": c}} for n, c in shots]}
    asc.routes[f"/appCustomProductPageVersions/v-{pid}/appCustomProductPageLocalizations"] = {"data": locs}


class CommittedContent(unittest.TestCase):
    def test_committed_pages_and_event_pass_apple_limits_and_text_rules(self):
        self.assertEqual(c.check(CONTENT, up.FL, up.LOCALES), [])

    def test_over_limit_dash_and_price_are_caught(self):
        self.assertTrue(c.text_problems("x", "a" * 31, 30))
        self.assertTrue(c.text_problems("x", "Quiz – daily", 50))
        self.assertTrue(c.text_problems("x", "Plus for 4,99 €", 50))
        self.assertEqual(c.text_problems("x", "Join on the same Wi-Fi", 50), [])  # a hyphen inside a word is fine

    def test_event_longer_than_31_days_or_published_too_early_is_refused(self):
        bad = {**CONTENT, "events": [{**DAILY, "event_end": "2027-01-16T00:00:00+01:00", "publish_start": "2026-11-30T00:00:00+01:00"}]}
        problems = " ".join(c.check(bad, up.FL, up.LOCALES))
        self.assertIn("31 days", problems)
        self.assertIn("14 days", problems)

    def test_wrong_image_size_is_refused(self):
        bad = {**CONTENT, "events": [{**DAILY, "card_image": "app_event/details.png"}]}
        self.assertTrue(any("card_image" in p for p in c.check(bad, up.FL, up.LOCALES)))

    def test_a_language_without_its_event_image_is_refused(self):
        # The holiday pictures show the app in the player's language; a missing one must fail before upload.
        bad = {**CONTENT, "events": [{**TOGETHER, "details_image": "app_event/together/{lang}/card.png"}]}
        problems = [p for p in c.check(bad, up.FL, up.LOCALES) if "details_image" in p]
        self.assertEqual(len(problems), 3)  # en, sk, cs each named
        self.assertTrue(any("together/sk/card.png" in p for p in problems))

    def test_two_events_with_one_reference_name_are_refused(self):
        # The steps find an event by its reference name: a duplicate would overwrite the other event.
        bad = {**CONTENT, "events": [DAILY, {**TOGETHER, "reference_name": DAILY["reference_name"]}]}
        self.assertTrue(any("unique" in p for p in c.check(bad, up.FL, up.LOCALES)))

    def test_earliest_publish_is_14_days_ahead_or_the_next_hour_when_that_is_past(self):
        ev = DAILY
        start = c.when(ev["event_start"])
        self.assertEqual(c.publish_start(ev, start - timedelta(days=20)), start - timedelta(days=14))
        self.assertEqual(c.publish_start(ev, NOW), datetime(2026, 12, 2, 11, 0, tzinfo=UTC))


class CustomPages(unittest.TestCase):
    def test_new_pages_get_every_locale_text_and_screenshots_in_committed_order(self):
        with FakeASC() as asc:
            m.step_custom_pages(up, "app")
        created = asc.posts("/appCustomProductPages")
        self.assertEqual([b["data"]["attributes"]["name"] for b in created], [p["name"] for p in CONTENT["custom_pages"]])
        texts = {i["attributes"]["locale"]: i["attributes"]["promotionalText"] for i in created[1]["included"] if "locale" in i.get("attributes", {})}
        self.assertEqual(texts["en-GB"], CONTENT["custom_pages"][1]["promotional_text"]["en"])
        self.assertEqual(texts["sk"], CONTENT["custom_pages"][1]["promotional_text"]["sk"])
        names = [b["data"]["attributes"]["fileName"] for b in asc.posts("/appScreenshots")]
        per_page = [n for p in CONTENT["custom_pages"] for _ in up.LOCALES for n in p["screenshots"]]
        self.assertEqual(names, per_page)
        self.assertTrue(all(b["data"]["attributes"]["screenshotDisplayType"] == "APP_IPHONE_67" for b in asc.posts("/appScreenshotSets")))

    def test_approved_page_matching_the_repo_is_left_alone(self):
        with FakeASC() as asc:
            for page in CONTENT["custom_pages"]:
                install_page(asc, page)
            m.step_custom_pages(up, "app")
        self.assertEqual(asc.writes, [])

    def test_changed_approved_page_opens_a_new_version_instead_of_editing_the_live_one(self):
        with FakeASC() as asc:
            for page in CONTENT["custom_pages"]:
                install_page(asc, page, promo="old text" if page is CONTENT["custom_pages"][0] else None)
            m.step_custom_pages(up, "app")
        self.assertEqual(len(asc.posts("/appCustomProductPageVersions")), 1)
        self.assertEqual(asc.writes[0][1], "/appCustomProductPageVersions")
        self.assertEqual(asc.posts("/appScreenshots"), [])  # same screenshots: nothing re-uploaded

    def test_reordered_screenshots_replace_the_set(self):
        with FakeASC() as asc:
            page = CONTENT["custom_pages"][0]
            install_page(asc, page, state="PREPARE_FOR_SUBMISSION", order=[1, 0, 2, 3, 4])
            for other in CONTENT["custom_pages"][1:]:
                install_page(asc, other)
            m.step_custom_pages(up, "app")
        deletes = [p for meth, p, _ in asc.writes if meth == "DELETE"]
        self.assertEqual(len(deletes), 5 * len(up.LOCALES))
        self.assertEqual(len(asc.posts("/appScreenshots")), 5 * len(up.LOCALES))

    def test_page_in_review_is_not_touched(self):
        with FakeASC() as asc:
            for page in CONTENT["custom_pages"]:
                install_page(asc, page, state="WAITING_FOR_REVIEW", promo="old text")
            m.step_custom_pages(up, "app")
        self.assertEqual(asc.writes, [])


def event_routes(asc, existing=None):
    asc.routes["/apps/app"] = {"data": {"attributes": {"primaryLocale": "en-US"}}}
    asc.routes["/apps/app/appAvailabilityV2"] = {"data": {"id": "av"}}
    asc.routes[f"{up.V2}/appAvailabilities/av/territoryAvailabilities"] = {"data": [
        {"attributes": {"available": t != "CHN"}, "relationships": {"territory": {"data": {"id": t}}}} for t in ("SVK", "CZE", "USA", "CHN")]}
    if existing:
        asc.routes["/apps/app/appEvents"] = {"data": existing}


def install_event(asc, ev, eid, state="DRAFT"):
    """An event in ASC that matches the repo: attributes, texts and the images of each locale's language.
    Its publish start is earlier than 'earliest' would give now, as after the first run."""
    want = m.event_attrs(up, "app", ev, NOW)
    want["territorySchedules"][0]["publishStart"] = "2026-12-01T09:00:00Z"
    locs = []
    for loc in up.LOCALES:
        t = ev["texts"][c.lang(loc)]
        locs.append({"id": f"{eid}-{loc}", "attributes": {"locale": loc, "name": t["name"], "shortDescription": t["short"], "longDescription": t["long"]}})
        asc.routes[f"/appEventLocalizations/{eid}-{loc}/appEventScreenshots"] = {"data": [
            {"id": f"i-{eid}-{loc}-{k}", "attributes": {"appEventAssetType": kind, "fileName": f"{p.stem}-{c.md5(p)[:8]}{p.suffix}",
                                                       "assetDeliveryState": {"state": "COMPLETE"}}}
            for k, kind in (("card_image", "EVENT_CARD"), ("details_image", "EVENT_DETAILS_PAGE")) for p in [c.image_path(up.FL, ev, k, c.lang(loc))]]}
    asc.routes[f"/appEvents/{eid}/localizations"] = {"data": locs}
    return {"id": eid, "attributes": {**want, "eventState": state}}


def uploaded_images(asc):
    return [b["data"]["attributes"]["fileName"] for b in asc.posts("/appEventScreenshots")]


class Event(unittest.TestCase):
    def test_new_events_are_free_in_every_available_territory(self):
        with FakeASC() as asc:
            event_routes(asc)
            m.step_event(up, "app", now=NOW)
        created = [b["data"]["attributes"] for b in asc.posts("/appEvents")]
        self.assertEqual([a["referenceName"] for a in created], [DAILY["reference_name"], TOGETHER["reference_name"]])
        self.assertEqual([a["badge"] for a in created], ["CHALLENGE", "SPECIAL_EVENT"])
        for attrs in created:
            self.assertEqual((attrs["purchaseRequirement"], attrs["purpose"]), ("NO_COST_ASSOCIATED", "APPROPRIATE_FOR_ALL_USERS"))
            sched = attrs["territorySchedules"][0]
            self.assertEqual(sched["territories"], ["CZE", "SVK", "USA"])  # China is not sold, so no event there
            self.assertLessEqual(c.when(sched["eventEnd"]) - c.when(sched["eventStart"]), timedelta(days=31))
        self.assertEqual(created[0]["territorySchedules"][0]["publishStart"], "2026-12-02T11:00:00Z")
        # The holiday event starts 2026-12-23: Apple shows it at most 14 days ahead, so no earlier than 12-09.
        self.assertEqual(created[1]["territorySchedules"][0]["publishStart"], "2026-12-08T23:00:00Z")
        self.assertEqual(len(asc.posts("/appEventLocalizations")), 2 * len(up.LOCALES))
        kinds = [b["data"]["attributes"]["appEventAssetType"] for b in asc.posts("/appEventScreenshots")]
        self.assertEqual(kinds, ["EVENT_CARD", "EVENT_DETAILS_PAGE"] * 2 * len(up.LOCALES))

    def test_holiday_images_follow_the_locale_language(self):
        # The pictures show the app's Together screens in sk, cs or en: a Slovak player must not see the English app.
        with FakeASC() as asc:
            event_routes(asc)
            m.step_event(up, "app", now=NOW)
        names = uploaded_images(asc)[2 * len(up.LOCALES):]  # after the daily challenge's
        card = {loc: names[2 * i] for i, loc in enumerate(up.LOCALES)}
        expect = {loc: f"card-{c.md5(up.FL / 'app_event/together' / c.lang(loc) / 'card.png')[:8]}.png" for loc in up.LOCALES}
        self.assertEqual(card, expect)
        self.assertEqual(card["en-GB"], card["en-US"])
        self.assertEqual(len({card["en-GB"], card["sk"], card["cs"]}), 3)

    def test_rerun_keeps_an_earlier_publish_start_and_writes_nothing(self):
        with FakeASC() as asc:
            event_routes(asc)
            event_routes(asc, [install_event(asc, DAILY, "e1"), install_event(asc, TOGETHER, "e2")])
            m.step_event(up, "app", now=NOW)
        self.assertEqual(asc.writes, [])

    def test_event_in_review_is_not_edited_and_does_not_hold_back_the_next(self):
        with FakeASC() as asc:
            event_routes(asc)
            daily = {"id": "e1", "attributes": {"referenceName": DAILY["reference_name"], "badge": "PREMIERE", "eventState": "WAITING_FOR_REVIEW"}}
            together = install_event(asc, TOGETHER, "e2")
            together["attributes"]["priority"] = "NORMAL"
            event_routes(asc, [daily, together])
            m.step_event(up, "app", now=NOW)
        self.assertEqual(asc.writes, [("PATCH", "/appEvents/e2", {"data": {"type": "appEvents", "id": "e2", "attributes": {"priority": "HIGH"}}})])


def review_routes(asc, subs, page_state="PREPARE_FOR_SUBMISSION"):
    for page in CONTENT["custom_pages"]:
        install_page(asc, page, state=page_state)
    asc.routes["/apps/app/appEvents"] = {"data": [{"id": f"e{i}", "attributes": {"referenceName": ev["reference_name"], "eventState": "DRAFT"}}
                                                   for i, ev in enumerate(CONTENT["events"], 1)]}
    asc.routes["/reviewSubmissions"] = {"data": subs}
    asc.routes["/reviewSubmissions/rs-13/items"] = {"data": [
        {"id": "item-v13", "attributes": {"state": "READY_FOR_REVIEW"}, "relationships": {"appStoreVersion": {"data": {"type": "appStoreVersions", "id": "v13"}}}}]}


VERSION_SUB = {"id": "rs-13", "attributes": {"state": "WAITING_FOR_REVIEW"},
               "relationships": {"appStoreVersionForReview": {"data": {"type": "appStoreVersions", "id": "v13"}}}}


class MarketingReview(unittest.TestCase):
    def test_items_go_into_their_own_submission_while_the_app_version_waits(self):
        with FakeASC() as asc:
            review_routes(asc, [VERSION_SUB])
            r.step_marketing_review(up, "app")
        self.assertEqual(len(asc.posts("/reviewSubmissions")), 1)
        items = asc.posts("/reviewSubmissionItems")
        self.assertEqual(len(items), len(CONTENT["custom_pages"]) + len(CONTENT["events"]))
        self.assertTrue(all(i["data"]["relationships"]["reviewSubmission"]["data"]["id"] != "rs-13" for i in items))
        self.assertEqual(asc.writes[-1][0:2], ("PATCH", "/reviewSubmissions/<new>"))

    def test_second_items_only_submission_in_review_is_refused_before_any_write(self):
        busy = {"id": "rs-items", "attributes": {"state": "IN_REVIEW"}, "relationships": {}}
        with FakeASC() as asc:
            review_routes(asc, [VERSION_SUB, busy])
            with self.assertRaises(SystemExit):
                r.step_marketing_review(up, "app")
        self.assertEqual(asc.writes, [])

    def test_rerun_after_a_refused_event_reuses_the_open_draft_and_adds_only_the_events(self):
        # Run 46863365997: the draft got the three pages, then Apple refused the event; nothing was submitted.
        draft = {"id": "rs-draft", "attributes": {"state": "READY_FOR_REVIEW"}, "relationships": {}}
        with FakeASC() as asc:
            review_routes(asc, [VERSION_SUB, draft], page_state="READY_FOR_REVIEW")
            asc.routes["/reviewSubmissions/rs-draft/items"] = {"data": [
                {"id": f"item-{p['name']}", "relationships": {"appCustomProductPageVersion": {"data": {"id": f"v-p-{p['name']}"}}}}
                for p in CONTENT["custom_pages"]]}
            r.step_marketing_review(up, "app")
        self.assertEqual(asc.posts("/reviewSubmissions"), [])
        items = asc.posts("/reviewSubmissionItems")
        self.assertEqual([i["data"]["relationships"]["appEvent"]["data"]["id"] for i in items], ["e1", "e2"])
        self.assertEqual(asc.writes[-1][0:2], ("PATCH", "/reviewSubmissions/rs-draft"))

    def test_refused_event_says_so_and_leaves_the_submission_unsubmitted(self):
        refuse = lambda method, path, body: path == "/reviewSubmissionItems" and "appEvent" in body["data"]["relationships"]
        with FakeASC(refuse) as asc:
            review_routes(asc, [VERSION_SUB])
            with self.assertRaises(SystemExit) as stop:
                r.step_marketing_review(up, "app")
        self.assertIn("custom-pages-review", str(stop.exception.code))
        self.assertFalse(any(meth == "PATCH" for meth, _, _ in asc.writes))

    def test_pages_review_takes_the_event_out_of_the_draft_and_submits_the_pages(self):
        draft = {"id": "rs-draft", "attributes": {"state": "READY_FOR_REVIEW"}, "relationships": {}}
        with FakeASC() as asc:
            review_routes(asc, [VERSION_SUB, draft])
            asc.routes["/reviewSubmissions/rs-draft/items"] = {"data": [{"id": "item-event", "relationships": {"appEvent": {"data": {"id": "e1"}}}}]}
            r.step_custom_pages_review(up, "app")
        self.assertIn(("DELETE", "/reviewSubmissionItems/item-event", None), asc.writes)
        items = asc.posts("/reviewSubmissionItems")
        self.assertEqual(len(items), len(CONTENT["custom_pages"]))
        self.assertTrue(all("appCustomProductPageVersion" in i["data"]["relationships"] for i in items))
        self.assertEqual(asc.writes[-1][0:2], ("PATCH", "/reviewSubmissions/rs-draft"))


def pages_draft(asc, rs_id="rs-pages"):
    """The submission the failed run of 2026-12-02 left: three pages, not submitted. Apple links it to the
    platform's latest version through appStoreVersionForReview although it holds no version."""
    asc.routes[f"/reviewSubmissions/{rs_id}/items"] = {"data": [
        {"id": f"item-{p['name']}", "attributes": {"state": "READY_FOR_REVIEW"},
         "relationships": {"appStoreVersion": {"data": None}, "appCustomProductPageVersion": {"data": {"type": "appCustomProductPageVersions", "id": f"v-p-{p['name']}"}}}}
        for p in CONTENT["custom_pages"]]}
    return {"id": rs_id, "attributes": {"state": "READY_FOR_REVIEW"},
            "relationships": {"appStoreVersionForReview": {"data": {"type": "appStoreVersions", "id": "v13"}}}}


EVENT_IN_REVIEW = {"id": "rs-event", "attributes": {"state": "WAITING_FOR_REVIEW"}, "relationships": {}}


class StuckPages(unittest.TestCase):
    def test_open_pages_submission_counts_as_items_only_and_is_submitted(self):
        with FakeASC() as asc:
            review_routes(asc, [pages_draft(asc)], page_state="READY_FOR_REVIEW")
            r.step_custom_pages_review(up, "app")
        self.assertEqual(asc.writes[-1][0:2], ("PATCH", "/reviewSubmissions/rs-pages"))
        self.assertEqual(asc.posts("/reviewSubmissions") + asc.posts("/reviewSubmissionItems"), [])

    def test_refused_while_the_event_is_in_review_exits_with_a_plain_message(self):
        refuse = lambda method, path, body: method == "PATCH"
        with FakeASC(refuse) as asc:
            review_routes(asc, [pages_draft(asc), EVENT_IN_REVIEW], page_state="READY_FOR_REVIEW")
            asc.routes["/apps/app/appEvents"]["data"][0]["attributes"]["eventState"] = "WAITING_FOR_REVIEW"
            asc.routes["/reviewSubmissions/rs-event/items"] = {"data": [
                {"id": "item-e1", "attributes": {"state": "READY_FOR_REVIEW"}, "relationships": {"appEvent": {"data": {"type": "appEvents", "id": "e1"}}}}]}
            with self.assertRaises(SystemExit) as stop:
                r.step_custom_pages_review(up, "app")
        self.assertIn("rs-event", str(stop.exception.code))
        self.assertEqual([w[0:2] for w in asc.writes], [("PATCH", "/reviewSubmissions/rs-pages")])

    def test_unreadable_items_are_never_taken_for_an_items_only_submission(self):
        with FakeASC() as asc:
            asc.routes["/reviewSubmissions/rs-x/items"] = {"_error": 500}
            self.assertTrue(r.classify(up, {"id": "rs-x"})[0])

    def test_status_is_read_only_and_names_each_item(self):
        out = io.StringIO()
        with FakeASC() as asc, contextlib.redirect_stdout(out):
            review_routes(asc, [VERSION_SUB, pages_draft(asc)], page_state="READY_FOR_REVIEW")
            r.step_marketing_status(up, "app")
        self.assertEqual(asc.writes, [])
        text = out.getvalue()
        self.assertIn("submission rs-pages: READY_FOR_REVIEW, submitted not yet; items only: 3 appCustomProductPageVersion", text)
        self.assertIn("holds app version v13", text)
        self.assertIn("appCustomProductPageVersion v-p-Play by voice: item item-Play by voice READY_FOR_REVIEW", text)
        # The link is what goes under the videos, so the status has to show it (or say there is none yet).
        self.assertIn("link Play by voice: ", text)


class ApiErrors(unittest.TestCase):
    def test_associated_error_names_the_missing_attribute(self):
        # The shape of the 409 Apple returned in run 46863365997; the old 600-character cut hid the attribute.
        body = json.dumps({"errors": [{"status": "409", "code": "STATE_ERROR.ENTITY_STATE_INVALID", "title": "appEvent is not in a valid state.",
                                       "detail": "x" * 700, "meta": {"associatedErrors": {"/v1/appEvents/6841913884": [
                                           {"code": "ENTITY_ERROR.ATTRIBUTE.REQUIRED", "title": "The provided entity is missing a required attribute",
                                            "detail": "You must provide a value for the attribute 'deepLink' with this request",
                                            "source": {"pointer": "/data/attributes/deepLink"}}]}}}]})
        lines = up.api_errors(body)
        self.assertEqual(len(lines), 2)
        self.assertIn("/v1/appEvents/6841913884", lines[1])
        self.assertIn("/data/attributes/deepLink", lines[1])
        self.assertIn("x" * 700, lines[0])  # nothing cut

    def test_non_json_error_is_shown_as_is(self):
        self.assertEqual(up.api_errors("Bad Gateway"), ["Bad Gateway"])


class EventDeepLink(unittest.TestCase):
    """Apple asks for an event deep link before review. No link opens the daily challenge yet, so the event
    uses the shared quiz link with a value the app (1.3) does not take as a quiz token: the app opens on Home."""

    def test_event_deep_links_open_the_live_app(self):
        aasa = json.loads((up.FL.parents[2] / "website/src/.well-known/apple-app-site-association").read_text())
        live = next(d for d in aasa["applinks"]["details"] if "KAGWHPZZFQ.com.missinghue.hangs" in d["appIDs"])
        for ev in CONTENT["events"]:
            path, _, query = ev["deep_link"].removeprefix("https://trubbo.app").partition("?")
            params = dict(kv.split("=", 1) for kv in query.split("&") if kv)
            self.assertTrue(any(c["/"] == path and all(params.get(k) for k in c.get("?", {})) for c in live["components"]), ev["reference_name"])

    def test_event_deep_links_are_no_quiz_or_room_token(self):
        # SharedQuizLink.isToken: 8 to 64 of A-Z a-z 0-9 _ -. A token would start a quiz that does not exist
        # ("together" would be one, so the holiday event uses "spolu").
        for ev in CONTENT["events"]:
            token = ev["deep_link"].partition("s=")[2]
            self.assertIsNone(re.fullmatch(r"[A-Za-z0-9_-]{8,64}", token), ev["reference_name"])
            self.assertNotIn("/join", ev["deep_link"])

    def test_missing_deep_link_is_refused_before_upload(self):
        bad = {**CONTENT, "events": [{**DAILY, "deep_link": None}]}
        self.assertTrue(any("deep_link" in p for p in c.check(bad, up.FL, up.LOCALES)))


if __name__ == "__main__":
    unittest.main()
