"""/v1/orders — create, read, list, retry generation orders.

`POST /v1/orders` authenticates via a StoreKit JWS in the `X-StoreKit-JWS`
header, **or** (#95 founder path, payments deferred) via the `X-Admin-Key`
header, and creates (or idempotently returns) a generation order + job. A
quiz-agent bearer JWT is also REQUIRED (#103 F3) alongside either of those —
a bearer-less order writes `user_id=NULL`, which orphans the generated pack:
the quiz-agent ownership check requires `user_id = :subject_id` (NULL never
matches → 404) and it never appears in `GET /v1/orders`, so the pack is paid
for, generated (LLM cost spent), and then permanently unplayable/unlistable.

`GET /v1/orders` lists the caller's own orders (bearer JWT required).

`GET /v1/orders` lists the caller's own orders (bearer JWT required).

`GET /v1/orders/{order_id}` returns the order plus a snapshot of its job.
Requires the admin key or a bearer JWT matching the order's `user_id` — the
Phase-1 unauthenticated read is closed (#95).

Both reads show what generation cost us (`llm_cost_usd`, `search_cost_cents`,
`job.total_cost_cents`, and `job.error`, whose budget cut-off text quotes the
cents spent) only to a valid admin key (#217 task 217.3). A pack owner gets
null / 0 instead: the fields stay in the schema because shipped iOS builds
decode them (non-optional ints), but our cost of goods is not the buyer's
business.

`POST /v1/orders/{order_id}/retry` accepts the same bearer identity as the
read above, in addition to the StoreKit JWS and the admin key (#146 Option B):
a consumable's proof cannot be re-read once finished, so proof-only
authorisation made a paid order unrecoverable as soon as the view holding it
went away.

Ops note: prod machines auto-suspend; the first order after idle waits for the
worker machine to wake, so early progress can sit at 0% for tens of seconds —
accepted for the founder-only phase (#95 Session 1).
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated, Literal, Optional

import sentry_sdk
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from arq.connections import ArqRedis

from quiz_shared.languages import (
    QUIZ_LANGUAGES,
    is_dark_language,
    pack_order_languages,
)
from quiz_shared.store_ids import BETA_BUNDLE_ID, canonical_product_id
from quiz_shared.utils.user_text import clean_user_text

from ... import app_switches, order_budget, pack_reuse, topic_check
from ...audience import Audience
from ...config import Settings, get_settings
from ...db.models.job import GenerationJob, attempt_job_id
from ...db.models.order import GenerationOrder
from ...db.models.pack import QuestionPack
from ...db.session import AsyncSessionLocal, get_session
from ...rate_limit import limiter
from ...sse import event_stream
from ...storekit import (
    AppleJWSVerifier,
    JWSError,
    JWSWrongBundle,
    SignedTransaction,
)
from ...storekit.jws_cache import verify_jws_cached
from ...storekit.revocation import assert_not_revoked
from ..deps import (
    admin_key_presented,
    admin_key_valid,
    check_admin_key,
    get_arq_pool,
    get_jws_verifier,
    get_redis_url,
    optional_user,
    require_user,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/orders", tags=["orders"])

# Server-authoritative product → question count mapping.
_PRODUCT_TIERS: dict[str, int] = {
    "pack_10": 10,
    "pack_20": 20,
    "pack_30": 30,
    "pack_50": 50,
}

# The app's supported quiz languages now live in quiz_shared.languages
# (#168 — batch translation pipeline SK/CS, DD14): quiz-agent's session
# validator reads the same lists, so the two services cannot drift into
# accepting different sets.

# Admin-created orders (#95) synthesize their own transaction ids. The prefix
# keeps them disjoint from Apple's numeric transaction ids so a founder order
# can never squat the idempotency slot of a future real purchase.
_ADMIN_TX_PREFIX = "admin-"


# ---------------------------------------------------------------------------
# Request / response models
# ---------------------------------------------------------------------------


class CreateOrderRequest(BaseModel):
    transaction_id: str
    product_id: str
    prompt: str
    language: str
    target_count: int  # informational; server derives authoritative count from product_id
    # Capped at the DB column width (String(64)): a longer value used to pass
    # validation and 500 on INSERT after the purchase was already verified.
    # The iOS order form sends neither field today (#138), so nothing legit
    # comes near the cap.
    category: Optional[str] = Field(default=None, max_length=64)
    theme: Optional[str] = Field(default=None, max_length=64)
    # #224 224.3: difficulty the buyer picked (the app requires it; generated
    # packs came out too easy). Optional so builds shipped before the picker
    # keep working (NULL = mixed batch, today's behaviour).
    difficulty: Optional[Literal["easy", "medium", "hard"]] = None
    # #236 236.1: who the pack is written for — a content setting, never a
    # person's age. Optional so shipped builds keep working (None = adults,
    # today's pack).
    audience: Optional[Audience] = None

    # Before the length guard, so a paste padded with invisible characters is
    # judged (and stored, and shown back) by what the player actually sees.
    @field_validator("prompt")
    @classmethod
    def _drop_invisible_characters(cls, value: str) -> str:
        return clean_user_text(value)


class TopicCheckRequest(BaseModel):
    """#233: the order form's text, checked before the player pays."""

    prompt: str
    language: str
    # #236: a child band checks with the stricter child tier.
    audience: Optional[Audience] = None

    # Judged by what the player sees, exactly like `CreateOrderRequest`.
    @field_validator("prompt")
    @classmethod
    def _drop_invisible_characters(cls, value: str) -> str:
        return clean_user_text(value)


class TopicCheckResponse(BaseModel):
    # Plain string (not an enum) so the response contract stays expand-only.
    # ok | softened | blocked; anything unknown a client treats as ok.
    verdict: str


class OrderCreatedResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    order_id: uuid.UUID
    status: str
    created_at: datetime


class JobSnapshotResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: uuid.UUID
    status: str
    progress: int
    retry_count: int
    total_cost_cents: int
    error: Optional[str]
    updated_at: datetime


class OrderSnapshotResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    order_id: uuid.UUID
    status: str
    product_id: str
    target_count: int
    language: str
    category: Optional[str]
    theme: Optional[str]
    # The topic the buyer typed — the only thing that tells two packs apart
    # on Home / My packs (TestFlight 2026-10-10: cards read just "EN").
    # Additive and nullable so older clients keep decoding. Only ever served
    # to the order's owner (or the admin key), like the rest of the snapshot.
    prompt: Optional[str] = None
    # #224 224.3: plain string (not an enum) so the response contract stays
    # expand-only. None = mixed batch.
    difficulty: Optional[str] = None
    # #236: plain string, expand-only like `difficulty`. None = adults.
    audience: Optional[str] = None
    created_at: datetime
    delivered_at: Optional[datetime]
    pack_id: Optional[uuid.UUID]
    # #103 F5: how many questions actually survived generation vs. how many
    # were paid for — additive so a client can detect+surface a shortfall
    # instead of silently receiving fewer questions than target_count.
    # None until the pack is persisted (no pack_id yet).
    actual_count: Optional[int]
    # #182: `generating` while the worker is still adding questions to an
    # already-playable pack (pack_id set, status still in_progress);
    # `complete` / `failed` once it stops. None without a pack.
    pack_generation_status: Optional[str] = None
    # #256.3: questions the web fact-check let through / dropped, summed over
    # the whole order (batches, top-ups, retries). None = no counts (older
    # order), so a client shows nothing. Additive, like the fields above.
    factcheck_passed_count: Optional[int] = None
    factcheck_dropped_count: Optional[int] = None
    # Measured spend (#95 decision 5). Admin key only (#217 task 217.3):
    # everyone else gets None / 0, see `_order_snapshot`.
    llm_cost_usd: Optional[Decimal]
    search_cost_cents: int
    # #103 F4c: set on terminal failure (_handle_failure / the sweep) so a
    # client/admin can actually see it — previously written but never read.
    refund_eligible: bool
    job: Optional[JobSnapshotResponse]


class OrderListResponse(BaseModel):
    orders: list[OrderSnapshotResponse]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _validate_guards(body: CreateOrderRequest) -> None:
    """Raise HTTPException for prompt length or language violations."""
    if not (1 <= len(body.prompt.strip()) <= 1000):
        raise HTTPException(
            status_code=422,
            detail="prompt must be between 1 and 1000 characters (after stripping whitespace)",
        )
    # #168 DD14/DD15, soft phase: an unknown code is a bug or a probe and 422s,
    # but a *known* code that is merely not orderable today (everything but
    # English, DD15) is still accepted with a WARNING + Sentry breadcrumb —
    # every installed build still offers all ten languages in the order form,
    # and this order is a real purchase Apple has already charged for. It would
    # be the worst possible place to start rejecting. Hardening to 422 waits
    # for the gated client build (T26).
    if body.language not in QUIZ_LANGUAGES:
        raise HTTPException(
            status_code=422,
            detail=f"language must be one of {sorted(QUIZ_LANGUAGES)}",
        )
    orderable = pack_order_languages()
    if is_dark_language(body.language, orderable):
        # #231: no build offers it, so nothing needs the soft phase; and an
        # accepted order is generated and paid for.
        raise HTTPException(
            status_code=422,
            detail=f"language {body.language!r} is not orderable "
            f"(orderable: {', '.join(orderable)})",
        )
    if body.language not in orderable:
        logger.warning(
            "Pack ordered in non-orderable language %r (orderable: %s); "
            "accepted for legacy clients (#168)",
            body.language,
            ",".join(orderable),
        )
        sentry_sdk.add_breadcrumb(
            category="language",
            level="warning",
            message=f"non-orderable pack language accepted: {body.language}",
            data={"language": body.language},
        )


def _report_verified_reject(
    tx: Optional[SignedTransaction], reason: str, detail: str
) -> None:
    """Leave a trail when an already-VERIFIED (Apple-charged) purchase is rejected.

    Adversarial audit 2026-07-30: past JWS verification Apple has already
    charged the customer, yet both post-verification reject branches below
    (unmapped `product_id`, guard violation) returned a 4xx with **zero**
    trail anywhere — this module had no logger, Sentry only reports 5xx, and
    `uvicorn.access` is pinned to WARNING (app/logging_config.py). A real
    purchase could therefore disappear with nothing to reconcile or refund
    from.

    Deliberately observability-only: it does NOT persist an order row for the
    reject. Recording rejected purchases as first-class rows (a record-first
    order lifecycle, so support has a durable handle on a paid-but-refused
    transaction) is a separate design decision — it needs a schema/status
    change plus a refund policy, not a log line.
    """
    if tx is None:
        # Admin path (#95): no Apple charge behind the request, nothing to
        # reconcile — a rejected founder order is just a bad request.
        return
    message = (
        "verified StoreKit purchase rejected before any order row was written: "
        f"reason={reason} transaction_id={tx.transaction_id} "
        f"product_id={tx.product_id} detail={detail}"
    )
    logger.error(message)
    sentry_sdk.capture_message(message, level="error")


def _idempotent_replay_response(existing: GenerationOrder) -> JSONResponse:
    """The 200 body returned when this transaction_id already has an order.

    Shared by the two ways a duplicate create is detected: the up-front SELECT
    and the concurrent-insert loser (see `create_order`), so both replies are
    byte-identical — a client must not be able to tell which path it hit.
    """
    return JSONResponse(
        status_code=200,
        content={
            "order_id": str(existing.id),
            "status": existing.status,
            "created_at": existing.created_at.isoformat(),
        },
    )


# Shipped iOS builds show a failed create's `detail` string verbatim, so the
# paused message is localized here by Accept-Language. A paid user's StoreKit
# proof stays pending on the device and is spent on the next attempt, hence
# "your payment is saved" on the StoreKit path.
_ORDERS_PAUSED = {
    "sk": "Objednávanie je zatiaľ pozastavené. Skús to neskôr.",
    "cs": "Objednávání je zatím pozastavené. Zkus to později.",
    "uk": "Замовлення поки що призупинені. Спробуй пізніше.",
    "en": "Ordering is paused for now. Try again later.",
}
_ORDERS_PAUSED_PAID = {
    "sk": "Objednávanie je zatiaľ pozastavené. Platba ostáva uložená, skús to neskôr.",
    "cs": "Objednávání je zatím pozastavené. Platba zůstává uložená, zkus to později.",
    "uk": "Замовлення поки що призупинені. Оплата збережена, спробуй пізніше.",
    "en": "Ordering is paused for now. Your payment is saved, try again later.",
}


def _orders_paused_detail(accept_language: Optional[str], paid: bool) -> str:
    """The paused-orders message in the first of sk/cs/uk/en the client accepts."""
    messages = _ORDERS_PAUSED_PAID if paid else _ORDERS_PAUSED
    for part in (accept_language or "").split(","):
        code = part.split(";")[0].strip().split("-")[0].lower()
        if code in messages:
            return messages[code]
    return messages["en"]


# Shown verbatim by shipped builds, like the paused message. The date is when
# the oldest order in the window ages out, i.e. when the next one is allowed.
_TESTER_CAP_REACHED = {
    "sk": "Týždenný limit testovacích balíkov je vyčerpaný. Ďalší sa dá vytvoriť od {date}.",
    "cs": "Týdenní limit testovacích balíčků je vyčerpaný. Další půjde vytvořit od {date}.",
    "uk": "Тижневий ліміт тестових наборів вичерпано. Наступний можна створити з {date}.",
    "en": "You've used this week's test packs. You can create the next one on {date}.",
}
# #231 — Ukrainian: day + genitive month ("25 листопада"), never a bare number.
_UK_MONTHS_GEN = (
    "січня", "лютого", "березня", "квітня", "травня", "червня",
    "липня", "серпня", "вересня", "жовтня", "листопада", "грудня",
)
_EN_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_TESTER_CAP_WINDOW = timedelta(days=7)


def _tester_cap_detail(accept_language: Optional[str], next_allowed: datetime) -> str:
    """The cap message in the first of sk/cs/uk/en the client accepts."""
    lang = "en"
    for part in (accept_language or "").split(","):
        code = part.split(";")[0].strip().split("-")[0].lower()
        if code in _TESTER_CAP_REACHED:
            lang = code
            break
    if lang == "en":
        date = f"{_EN_MONTHS[next_allowed.month - 1]} {next_allowed.day}"
    elif lang == "uk":
        date = f"{next_allowed.day} {_UK_MONTHS_GEN[next_allowed.month - 1]}"
    else:
        date = f"{next_allowed.day}. {next_allowed.month}"
    return _TESTER_CAP_REACHED[lang].format(date=date)


async def _tester_cap_next_allowed(
    session: AsyncSession, user_id: str, cap: int
) -> Optional[datetime]:
    """When this account may order again, or None if it is under the cap.

    Counts the account's Sandbox (TestFlight) orders in the last 7 days.
    """
    since = datetime.now(timezone.utc) - _TESTER_CAP_WINDOW
    stmt = (
        select(GenerationOrder.created_at)
        .where(
            GenerationOrder.user_id == user_id,
            GenerationOrder.storekit_environment == "Sandbox",
            GenerationOrder.created_at > since,
        )
        .order_by(GenerationOrder.created_at.desc())
        .limit(cap)
    )
    recent = (await session.execute(stmt)).scalars().all()
    if len(recent) < cap:
        return None
    # The cap-th newest order is the one whose aging out frees a slot.
    oldest = recent[-1]
    if oldest.tzinfo is None:
        oldest = oldest.replace(tzinfo=timezone.utc)
    return oldest + _TESTER_CAP_WINDOW


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.post("/topic-check", response_model=TopicCheckResponse)
@limiter.limit("20/minute")
async def check_order_topic(
    request: Request,
    body: TopicCheckRequest,
    user_id: Annotated[str, Depends(require_user)],
) -> TopicCheckResponse:
    """#233: sort the order text into ok / softened / blocked before payment.

    Same length bounds as `create_order`, so a text the order would refuse is
    never checked. Fails open (`ok`): see `app.topic_check`.
    """
    prompt = body.prompt.strip()
    if not (1 <= len(prompt) <= 1000):
        raise HTTPException(
            status_code=422,
            detail="prompt must be between 1 and 1000 characters (after stripping whitespace)",
        )
    verdict, failed = await topic_check.check_topic(prompt, audience=body.audience)
    logger.info(
        "topic check verdict=%s failed=%s language=%s audience=%s",
        verdict, failed, body.language, body.audience,
    )
    return TopicCheckResponse(verdict=verdict)


@router.post("", status_code=202, response_model=OrderCreatedResponse)
async def create_order(
    request: Request,
    body: CreateOrderRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    arq_pool: Annotated[ArqRedis, Depends(get_arq_pool)],
    verifier: Annotated[AppleJWSVerifier, Depends(get_jws_verifier)],
    settings: Annotated[Settings, Depends(get_settings)],
    user_id: Annotated[str, Depends(require_user)],
    x_storekit_jws: Annotated[Optional[str], Header()] = None,
) -> OrderCreatedResponse:
    """Create a generation order from a verified StoreKit JWS or admin key.

    The admin-key path (#95, payments deferred) skips StoreKit entirely: the
    founder build sends `X-Admin-Key` plus a self-generated
    `admin-{uuid}` transaction id. A quiz-agent bearer JWT is REQUIRED
    alongside either path (#103 F3) — it links the order to that account so
    it shows up in `GET /v1/orders` and so the generated pack is ever
    playable (the quiz-agent ownership check needs a real `user_id`; NULL
    never matches). `require_user` raises 401 before this body runs when the
    bearer is missing or invalid, and 503 if bearer auth isn't configured.

    Returns 202 on creation and 200 on idempotent replay (same transaction_id),
    including when two requests for one purchase race each other into the
    INSERT — see the `IntegrityError` branch below.
    """
    # Non-None once a JWS verified, i.e. once Apple has certainly charged for
    # this transaction — every reject after that point must leave a trail
    # (`_report_verified_reject`).
    verified_tx: Optional[SignedTransaction] = None

    if x_storekit_jws:
        # 1. Verify JWS
        try:
            tx = verifier.verify(x_storekit_jws)
            # Second half of the revocation gate (#133 close-out): the verifier
            # only sees revocation fields the presented bytes happen to carry,
            # so a client replaying its pre-refund JWS passes it. The
            # server-side record written by the App Store notification consumer
            # catches that replay. Same JWSError family → same 401.
            await assert_not_revoked(session, tx)
        except JWSWrongBundle as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except JWSError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        verified_tx = tx

        # 2. Cross-check body vs JWS payload. The verifier already mapped the
        # JWS product to the live catalog id (#234: the beta app buys
        # `beta.pack_30`); map the body's StoreKit id the same way, by the
        # VERIFIED bundle, and carry the live id from here on.
        body.product_id = canonical_product_id(tx.bundle_id, body.product_id)
        if body.transaction_id != tx.transaction_id or body.product_id != tx.product_id:
            _report_verified_reject(
                verified_tx,
                "body_jws_mismatch",
                f"body=({body.transaction_id!r}, {body.product_id!r})",
            )
            raise HTTPException(status_code=400, detail="JWS payload does not match body")
    elif admin_key_presented(request):
        check_admin_key(request, settings)
        if not body.transaction_id.startswith(_ADMIN_TX_PREFIX):
            raise HTTPException(
                status_code=400,
                detail=f"admin orders must use a {_ADMIN_TX_PREFIX!r}-prefixed transaction_id",
            )
        # The founder's beta build names its products `beta.…` (#234). An admin
        # order moves no money, so the live id is taken as-is.
        body.product_id = canonical_product_id(BETA_BUNDLE_ID, body.product_id)
    else:
        raise HTTPException(
            status_code=401,
            detail="X-StoreKit-JWS or X-Admin-Key header is required",
        )

    # 3. Authoritative target_count from product_id
    target_count = _PRODUCT_TIERS.get(body.product_id)
    if target_count is None:
        detail = (
            f"unknown product_id {body.product_id!r}; valid: {sorted(_PRODUCT_TIERS)}"
        )
        # A verified purchase for a product this deploy doesn't map (App Store
        # Connect tier added ahead of the backend) is money taken for nothing —
        # report it before the 400.
        _report_verified_reject(verified_tx, "unknown_product_id", detail)
        raise HTTPException(status_code=400, detail=detail)

    # 4. Guards (before any DB write)
    try:
        _validate_guards(body)
    except HTTPException as exc:
        _report_verified_reject(verified_tx, "guard_violation", str(exc.detail))
        raise

    # 5. Idempotency check
    stmt = select(GenerationOrder).where(GenerationOrder.transaction_id == body.transaction_id)
    existing = (await session.execute(stmt)).scalars().first()
    if existing is not None:
        return _idempotent_replay_response(existing)  # type: ignore[return-value]

    # 5b. Orders paused (#193 task 193.9). After the idempotency check, so a
    # replay of an order that already exists (and was paid for) still gets its
    # 200. A refused verified purchase leaves the reconciliation trail; the
    # device keeps the proof and spends it once ordering resumes. The live
    # switch is quiz-agent's DB row, env as the default (#207 task 207.18).
    if not await app_switches.orders_enabled(session, settings):
        detail = _orders_paused_detail(
            request.headers.get("accept-language"), paid=verified_tx is not None
        )
        _report_verified_reject(verified_tx, "orders_paused", detail)
        raise HTTPException(status_code=503, detail=detail)

    # 5c. Tester weekly cap. Sandbox purchases are free for TestFlight testers
    # but generation is not, so each account gets a few packs a week. After
    # the idempotency check so a replay still gets its 200; the device keeps
    # the Sandbox proof and spends it once a slot frees up.
    cap = settings.tester_weekly_pack_cap
    if cap > 0 and verified_tx is not None and verified_tx.environment == "Sandbox":
        next_allowed = await _tester_cap_next_allowed(session, user_id, cap)
        if next_allowed is not None:
            logger.info("tester weekly pack cap reached user=%s cap=%d", user_id, cap)
            raise HTTPException(
                status_code=429,
                detail=_tester_cap_detail(request.headers.get("accept-language"), next_allowed),
            )

    # 6. Insert order + job
    order = GenerationOrder(
        user_id=user_id,
        transaction_id=body.transaction_id,
        product_id=body.product_id,
        prompt=body.prompt,
        language=body.language,
        target_count=target_count,
        category=body.category,
        theme=body.theme,
        difficulty=body.difficulty,
        audience=body.audience,
        prompt_key=pack_reuse.prompt_key(body.prompt),
        # From the verified JWS only, never the request body: it decides
        # whether the mba backup (Claude subscription) may generate this order.
        storekit_environment=verified_tx.environment if verified_tx else None,
        status="pending",
        # The sweep measures 'pending' staleness by `enqueued_at`; stamp it at
        # the same point the row is parked at 'pending', here and on every
        # requeue, so a tick in the gap before the enqueue below sees a fresh
        # handoff instead of a stuck order.
        enqueued_at=datetime.now(timezone.utc),
    )
    try:
        session.add(order)
        await session.flush()  # get order.id

        job = GenerationJob(order_id=order.id, status="queued")
        session.add(job)
        await session.flush()  # get job.id

        order.job_id = job.id
        await session.flush()

        # Read the attempt key before the commit (same reason as in retry_order:
        # afterwards the ORM would need a lazy refresh, unavailable on this async
        # session). Counters are 0/0 here, so this first attempt has the same
        # deterministic id any duplicate enqueue of it would compute — arq drops the
        # duplicate instead of running two paid pipelines for one purchase.
        enqueue_id = attempt_job_id(order.id, job)

        await session.commit()
    except IntegrityError:
        # Concurrent duplicate create (adversarial audit 2026-07-30, reproduced
        # with two simultaneous POSTs on per-request sessions): both requests
        # can pass the step-5 SELECT — each in its own transaction, neither
        # seeing the other's uncommitted row — and then the loser's INSERT
        # trips the `transaction_id` unique index. Nothing caught that, so the
        # loser got a 500 even though its Apple purchase had succeeded: the
        # client sees a failed order it already paid for, and Sentry sees a
        # fake outage. The loser is not an error — it is exactly the idempotent
        # replay case, so roll back and answer with the winner's row via the
        # same response builder the step-5 path uses.
        #
        # Enqueue semantics are unchanged: only the winner reaches the enqueue
        # below, so one purchase still runs exactly one paid pipeline.
        await session.rollback()
        existing = (await session.execute(stmt)).scalars().first()
        if existing is None:
            # Not the transaction_id collision (some other constraint) — don't
            # swallow it into a fake 200.
            raise
        return _idempotent_replay_response(existing)  # type: ignore[return-value]

    # 6b. #225: another player's finished pack for the same prompt, language,
    # difficulty and audience (#236) → deliver a copy now, no generation run. Falls through to
    # the enqueue on no match or any failure.
    if await pack_reuse.try_reuse(session, order, job, settings):
        return OrderCreatedResponse(
            order_id=order.id, status=order.status, created_at=order.created_at
        )

    # 7. Enqueue ARQ — after commit so the worker can read the row.
    # #103 F4a: a Redis blip here used to leave the order 'pending' forever
    # (replay just returns it, and retry needs 'failed' — a 409). Mark it
    # failed+refund_eligible immediately instead so the client sees a clear
    # error and can retry via POST /v1/orders/{id}/retry rather than polling
    # a silently stuck order. The periodic sweep (app.worker.sweep) is the
    # remaining safety net for orders that slip past this point.
    try:
        await arq_pool.enqueue_job(
            "process_order",
            str(order.id),
            _job_id=enqueue_id,
            _queue_name=settings.order_queue_name,
        )
    except Exception as exc:
        job.status = "failed"
        job.error = f"enqueue failed: {exc!r}"
        order.status = "failed"
        order.refund_eligible = True
        await session.commit()
        raise HTTPException(
            status_code=503,
            detail=(
                "failed to enqueue generation job; order marked failed — "
                "retry via POST /v1/orders/{order_id}/retry"
            ),
        ) from exc

    # 8. Transition to in_progress
    order.status = "in_progress"
    await session.commit()

    return OrderCreatedResponse(order_id=order.id, status=order.status, created_at=order.created_at)


def _job_snapshot(
    job: Optional[GenerationJob], show_costs: bool
) -> Optional[JobSnapshotResponse]:
    if job is None:
        return None
    return JobSnapshotResponse(
        job_id=job.id,
        status=job.status,
        progress=job.progress,
        retry_count=job.retry_count,
        total_cost_cents=job.total_cost_cents if show_costs else 0,
        # Admin-only too: the budget cut-off message quotes the cents spent,
        # and other errors are raw exception reprs. No client reads it.
        error=job.error if show_costs else None,
        updated_at=job.updated_at,
    )


def _order_snapshot(
    order: GenerationOrder,
    job: Optional[GenerationJob],
    actual_count: Optional[int] = None,
    pack_generation_status: Optional[str] = None,
    *,
    show_costs: bool,
) -> OrderSnapshotResponse:
    """Serialize an order. `show_costs` is True only for a valid admin key."""
    return OrderSnapshotResponse(
        order_id=order.id,
        status=order.status,
        product_id=order.product_id,
        target_count=order.target_count,
        language=order.language,
        category=order.category,
        theme=order.theme,
        prompt=order.prompt,
        difficulty=order.difficulty,
        audience=order.audience,
        created_at=order.created_at,
        delivered_at=order.delivered_at,
        pack_id=order.pack_id,
        actual_count=actual_count,
        pack_generation_status=pack_generation_status,
        factcheck_passed_count=order.factcheck_passed_count,
        factcheck_dropped_count=order.factcheck_dropped_count,
        llm_cost_usd=order.llm_cost_usd if show_costs else None,
        search_cost_cents=order.search_cost_cents if show_costs else 0,
        refund_eligible=order.refund_eligible,
        job=_job_snapshot(job, show_costs),
    )


@router.get("", response_model=OrderListResponse)
async def list_orders(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    subject: Annotated[str, Depends(require_user)],
) -> OrderListResponse:
    """List the caller's own orders, newest first (#95 "My packs").

    Ownership comes from the quiz-agent bearer JWT — the same identity the
    voice-quiz app already holds, so delivered packs land in the right
    account without a second login.
    """
    stmt = (
        select(GenerationOrder)
        .where(GenerationOrder.user_id == subject)
        .order_by(GenerationOrder.created_at.desc())
    )
    orders = (await session.execute(stmt)).scalars().all()

    jobs_by_id: dict[uuid.UUID, GenerationJob] = {}
    job_ids = [o.job_id for o in orders if o.job_id is not None]
    if job_ids:
        job_stmt = select(GenerationJob).where(GenerationJob.id.in_(job_ids))
        jobs_by_id = {
            j.id: j for j in (await session.execute(job_stmt)).scalars().all()
        }

    # #103 F5: actual_count lives on question_packs, not generation_orders.
    packs_by_id: dict[uuid.UUID, tuple[Optional[int], str]] = {}
    pack_ids = [o.pack_id for o in orders if o.pack_id is not None]
    if pack_ids:
        pack_stmt = select(
            QuestionPack.id, QuestionPack.actual_count, QuestionPack.generation_status
        ).where(QuestionPack.id.in_(pack_ids))
        packs_by_id = {
            row.id: (row.actual_count, row.generation_status)
            for row in (await session.execute(pack_stmt)).all()
        }

    # The bearer authorises the list; an admin key is only an optional extra
    # that unlocks the cost fields, so a wrong one is ignored, not a 401.
    show_costs = admin_key_valid(request, settings)
    return OrderListResponse(
        orders=[
            _order_snapshot(
                o,
                jobs_by_id.get(o.job_id),
                *packs_by_id.get(o.pack_id, (None, None)),
                show_costs=show_costs,
            )
            for o in orders
        ]
    )


@router.get("/{order_id}", response_model=OrderSnapshotResponse)
async def get_order(
    request: Request,
    order_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    subject: Annotated[Optional[str], Depends(optional_user)],
) -> OrderSnapshotResponse:
    """Return order + job snapshot.

    Authz (#95, closes the Phase-1 unauthenticated read): a valid admin key
    sees any order; otherwise the bearer JWT subject must own the order.
    Auth is checked before existence so unauthenticated callers can't probe
    which order ids exist.
    """
    is_admin = False
    if admin_key_presented(request):
        check_admin_key(request, settings)
        is_admin = True
    elif subject is None:
        raise HTTPException(
            status_code=401,
            detail="Bearer token or X-Admin-Key is required",
        )

    stmt = select(GenerationOrder).where(GenerationOrder.id == order_id)
    order = (await session.execute(stmt)).scalars().first()
    if order is None:
        raise HTTPException(status_code=404, detail=f"order {order_id} not found")

    if not is_admin and order.user_id != subject:
        raise HTTPException(status_code=403, detail="order belongs to another account")

    job: Optional[GenerationJob] = None
    if order.job_id is not None:
        job_stmt = select(GenerationJob).where(GenerationJob.id == order.job_id)
        job = (await session.execute(job_stmt)).scalars().first()

    actual_count: Optional[int] = None
    pack_generation_status: Optional[str] = None
    if order.pack_id is not None:
        pack_stmt = select(
            QuestionPack.actual_count, QuestionPack.generation_status
        ).where(QuestionPack.id == order.pack_id)
        pack_row = (await session.execute(pack_stmt)).first()
        if pack_row is not None:
            actual_count, pack_generation_status = pack_row

    return _order_snapshot(
        order, job, actual_count, pack_generation_status, show_costs=is_admin
    )


@router.post("/{order_id}/retry", status_code=202, response_model=OrderCreatedResponse)
async def retry_order(
    request: Request,
    order_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    arq_pool: Annotated[ArqRedis, Depends(get_arq_pool)],
    verifier: Annotated[AppleJWSVerifier, Depends(get_jws_verifier)],
    redis_url: Annotated[str, Depends(get_redis_url)],
    settings: Annotated[Settings, Depends(get_settings)],
    subject: Annotated[Optional[str], Depends(optional_user)],
    x_storekit_jws: Annotated[Optional[str], Header()] = None,
) -> OrderCreatedResponse:
    """Re-enqueue a failed order (M-2).

    Authz — three accepted identities, checked before anything else:

    - ``X-StoreKit-JWS`` must verify and its ``transaction_id`` must match the
      order's recorded ``transaction_id`` (verification reuses the 60s Redis
      cache from #33 Task 1.11);
    - a valid ``X-Admin-Key`` (#95: admin orders have no JWS, and a failed
      founder order must stay retryable);
    - **(#146 Option B)** a quiz-agent bearer JWT whose subject equals
      ``order.user_id`` — the same identity `GET /v1/orders/{id}` authorises
      on. The StoreKit proof of a consumable cannot be re-read once finished,
      so it lived only in a view-scoped view model on iOS; a paid order whose
      view had been torn down was permanently unretryable. Ownership of the
      order row is proof enough, and it is durable.

    No credential at all → 401. A bearer that is not the order's owner → 403,
    the same answer the JWS-mismatch branch gives (a credential that does not
    belong to this order).

    Flow:
        409 if ``order.status != 'failed'``.
        422 if ``job.manual_retry_count >= 3`` (#103 F1: the manual-retry
        budget, separate from ``retry_count`` — the ARQ auto-attempt counter
        that is always 3 on a terminal failure, which used to make this
        endpoint permanently 422 for every real failure).
        422 if the order has spent its ceiling or its lifetime attempt budget
        (#145) — the order goes terminal + ``refund_eligible`` and the breach
        is reported to Sentry.
        Otherwise: ``SELECT ... FOR UPDATE`` row-locks order + job (R14 —
        prevents double-enqueue under concurrent retries), resets job to
        ``queued``/``progress=0``/``error=NULL``, advances ``retry_count`` and
        ``attempt_seq`` (the latter is what keeps the ARQ job id unique — #145
        replaced the old ``retry_count = 0`` trick), increments
        ``manual_retry_count``, flips order to ``pending`` → commit → ARQ
        enqueue → ``in_progress``.
    """
    tx = None
    # True when the bearer JWT is the ONLY credential presented — then the
    # order's `user_id` is what authorises the retry (checked below, once the
    # row is loaded).
    bearer_only = False
    if x_storekit_jws:
        redis_conn: Redis = Redis.from_url(redis_url, decode_responses=True)
        try:
            try:
                tx = await verify_jws_cached(
                    x_storekit_jws, verifier, redis_conn, session
                )
            except JWSWrongBundle as exc:
                raise HTTPException(status_code=403, detail=str(exc)) from exc
            except JWSError as exc:
                raise HTTPException(status_code=401, detail=str(exc)) from exc
        finally:
            await redis_conn.aclose()
    elif admin_key_presented(request):
        check_admin_key(request, settings)
    elif subject is not None:
        # #146 Option B. `optional_user` has already rejected a present-but-
        # invalid bearer with 401, so `subject` here is an authenticated
        # account id — it still has to own the order.
        bearer_only = True
    else:
        raise HTTPException(
            status_code=401,
            detail="X-StoreKit-JWS, X-Admin-Key or a bearer token is required",
        )

    # Row-lock order: concurrent retries must serialise so we don't double-enqueue
    # (ARQ's own dedup is best-effort, not transactional — see R14).
    order_stmt = (
        select(GenerationOrder).where(GenerationOrder.id == order_id).with_for_update()
    )
    order = (await session.execute(order_stmt)).scalars().first()
    if order is None:
        raise HTTPException(status_code=404, detail=f"order {order_id} not found")

    if tx is not None and order.transaction_id != tx.transaction_id:
        raise HTTPException(
            status_code=403,
            detail="JWS transaction_id does not match this order",
        )

    # #146: the bearer-only path's authorisation check. `order.user_id` is
    # NULL on pre-#103 rows, which never matches a subject — a retry that
    # cannot be tied to an account is refused rather than allowed.
    if bearer_only and order.user_id != subject:
        raise HTTPException(status_code=403, detail="order belongs to another account")

    if order.status != "failed":
        raise HTTPException(
            status_code=409,
            detail=(
                f"order status is {order.status!r}; only 'failed' orders can be retried"
            ),
        )

    if order.job_id is None:
        raise HTTPException(status_code=409, detail="order has no job to retry")

    job_stmt = (
        select(GenerationJob).where(GenerationJob.id == order.job_id).with_for_update()
    )
    job = (await session.execute(job_stmt)).scalars().first()
    if job is None:
        raise HTTPException(status_code=409, detail="order has no job to retry")

    if job.manual_retry_count >= 3:
        raise HTTPException(
            status_code=422,
            detail=(
                f"retry cap reached (manual_retry_count={job.manual_retry_count}, "
                "max=3)"
            ),
        )

    # #145: the money guard, and the one that binds first on expensive tiers.
    # The manual cap above counts retries; this one counts what they cost —
    # every attempt runs the full frontier pipeline (~$4.23 measured for
    # pack_30), so a purchase that has already burned its ceiling must stop
    # here rather than buy another sequence of paid runs. Same verdict the
    # sweep and the worker consult (app.order_budget).
    verdict = order_budget.evaluate(order, job)
    if not verdict.ok:
        order_budget.mark_exhausted(order, job, verdict)
        await session.commit()
        order_budget.report_breach(order.id, verdict, list(job.step_log or [])[-10:])
        raise HTTPException(status_code=422, detail=verdict.detail)

    job.status = "queued"
    job.progress = 0
    job.error = None
    # #145: NOT reset — this is the order's lifetime attempt counter, and
    # zeroing it was what handed each manual retry a fresh 3-attempt auto
    # budget. The retry claims the attempt it is about to enqueue, so an
    # enqueue that never runs still burns budget.
    job.retry_count = job.retry_count + 1
    job.attempt_seq = job.attempt_seq + 1
    job.manual_retry_count = job.manual_retry_count + 1
    order.status = "pending"
    # Fresh queue handoff: without this the sweep would keep measuring the
    # original purchase time and treat this requeue as stuck on its next tick.
    order.enqueued_at = datetime.now(timezone.utc)
    # Read the attempt key before the commit: after it the ORM would need a
    # lazy refresh to answer, which is not available on this async session.
    enqueue_id = attempt_job_id(order.id, job)
    await session.commit()

    # #172: the retry re-enters the SAME queue orders are created on, so a
    # deploy pointing orders at the session queue never splits one order's
    # attempts across two workers.
    await arq_pool.enqueue_job(
        "process_order",
        str(order.id),
        _job_id=enqueue_id,
        _queue_name=settings.order_queue_name,
    )

    order.status = "in_progress"
    await session.commit()

    return OrderCreatedResponse(
        order_id=order.id, status=order.status, created_at=order.created_at
    )


@router.get("/{order_id}/stream")
async def stream_order(
    order_id: uuid.UUID,
    verifier: Annotated[AppleJWSVerifier, Depends(get_jws_verifier)],
    redis_url: Annotated[str, Depends(get_redis_url)],
    x_storekit_jws: Annotated[Optional[str], Header()] = None,
    last_event_id: Annotated[Optional[str], Header()] = None,
) -> EventSourceResponse:
    """Stream generation progress as SSE events.

    Authz: ``X-StoreKit-JWS`` must verify to a ``SignedTransaction`` whose
    ``transaction_id`` matches the order's recorded ``transaction_id``.

    ``Last-Event-ID`` header: resume from that event (inclusive-exclusive,
    i.e. only events with ``event_id > Last-Event-ID`` are emitted). Omitting
    the header is treated as ``-1`` — all events replay from the beginning.
    """
    if not x_storekit_jws:
        raise HTTPException(status_code=401, detail="X-StoreKit-JWS header is required")

    # Open a *dedicated* Redis connection for this SSE request (pubsub holds a
    # socket open; we must not reuse the ARQ pool connection).
    redis_conn: Redis = Redis.from_url(redis_url, decode_responses=True)
    try:
        # One session covers both the revocation check inside verify_jws_cached
        # and the order lookup below (this route has no `get_session` dep — it
        # returns a streaming response that outlives a request-scoped session).
        async with AsyncSessionLocal() as session:
            try:
                tx = await verify_jws_cached(
                    x_storekit_jws, verifier, redis_conn, session
                )
            except JWSWrongBundle as exc:
                raise HTTPException(status_code=403, detail=str(exc)) from exc
            except JWSError as exc:
                raise HTTPException(status_code=401, detail=str(exc)) from exc

            # Fetch order to cross-check transaction_id.
            stmt = select(GenerationOrder).where(GenerationOrder.id == order_id)
            order = (await session.execute(stmt)).scalars().first()

        if order is None:
            raise HTTPException(status_code=404, detail=f"order {order_id} not found")

        if order.transaction_id != tx.transaction_id:
            raise HTTPException(
                status_code=403,
                detail="JWS transaction_id does not match this order",
            )

        # Parse Last-Event-ID; sentinel -1 means "replay everything".
        try:
            resume_from = int(last_event_id) if last_event_id is not None else -1
        except ValueError:
            resume_from = -1

    finally:
        # Close the verify-cache connection; event_stream opens its own.
        await redis_conn.aclose()

    return EventSourceResponse(
        event_stream(
            order_id=str(order_id),
            last_event_id=resume_from,
            session_factory=AsyncSessionLocal,
            redis_url=redis_url,
        ),
        headers={"X-Accel-Buffering": "no"},
    )
