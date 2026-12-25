"""Central LLM client factory (issue #53 — consolidate providers behind OpenRouter).

One place decides *where* LLM calls go and *which* concrete model serves each
logical role. Call sites ask the factory for a client (and, where the model is
configurable, a resolved model id); they never read an API key or hardcode a
``base_url``. The whole pipeline flips between providers with one env var:

    LLM_GATEWAY=direct      # canonical provider endpoints
    LLM_GATEWAY=openrouter  # everything OpenRouter can serve routes through OpenRouter
    LLM_GATEWAY=mixed       # offline runs: openrouter, but Claude ids must draw the
                            # Anthropic credit — fails loud without either key

Phase 0 of issue #53 proved OpenRouter serves chat + embeddings but **not**
audio (TTS / Whisper) or image (gpt-image-1). Those capabilities pass
``direct=True`` so they stay on canonical OpenAI regardless of the toggle.

Single source of truth for model ids is ``_REMAP_OPENROUTER`` (direct id ->
OpenRouter id). Logical roles below are a convenience layer over direct ids.

**Bedrock (2026-07-30, founder decision):** generation may additionally run on
AWS Bedrock (existing AWS credit) alongside OpenRouter. Any model id of the
form ``bedrock:<bedrock-model-id>`` routes ``chat_model()`` to a
``ChatBedrockConverse`` client with the id passed through verbatim (no remap
table to go stale). Requires ``langchain-aws`` installed and AWS credentials
(``AWS_ACCESS_KEY_ID``/``AWS_SECRET_ACCESS_KEY`` or ambient) — construction
fails loud otherwise; there is no silent fallback to another provider.

**Model policy (founder, 2026-07-30):** the generation pipeline always uses
the best available frontier models — quality over cost. Do not reintroduce
mini/flash-class models into generation, critique, scoring or translation
roles. (Serve-time roles like EVAL have their own cost model and are decided
separately.)

**Founder carve-outs (#135, 2026-08-03):** two verification-side roles are
explicitly exempt from the frontier-only rule — ``VERIFY`` (evidence
arbitration; "Gemini 3.1 Pro is overkill here") and ``ANSWERABILITY`` (the
round-trip answerability check, where a cheap model is the *point*: it proxies
a smart player, not an oracle). Both stay env-overridable via
``app.feature_flags``.
"""

import logging
import os
import random
from typing import Any, Optional, Union

import httpx
from openai import AsyncOpenAI, OpenAI

from . import anthropic_route

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

logger = logging.getLogger(__name__)

DIRECT = "direct"
OPENROUTER = "openrouter"
# #169 — dev-only: every chat role runs on the Claude Code subscription via
# ``claude -p`` (see session_cli.py). Never set on Fly.
SESSION = "session"
SESSION_PREFIX = "session:"
# Offline runs on the founder's Anthropic API credit: ``openrouter`` plus the
# #196 Claude-direct rule, made mandatory. Plain ``openrouter`` quietly sends
# Claude through OpenRouter when ANTHROPIC_API_KEY is missing; ``mixed``
# refuses instead. ``gateway()`` reports it as ``openrouter`` so every
# OpenRouter-aware call site (judge panel, cost delta, caching) behaves alike.
MIXED = "mixed"
_MIXED_KEYS = ("ANTHROPIC_API_KEY", "OPENROUTER_API_KEY")

BEDROCK_PREFIX = "bedrock:"

# #153 Phase 0.5 — optional per-call usage callback (quiz-pack-api's
# app.llm_usage), attached to every client `chat_openai` builds when set.
# `None` by default: quiz-agent's serve-time chat calls never register one,
# so this is a zero-behavior-change hook for that app. Typed loosely (not
# `BaseCallbackHandler`) so this module keeps no import-time dependency on
# langchain_core.callbacks beyond what chat_openai already needs lazily.
_usage_handler: Optional[Any] = None


def set_usage_handler(handler: Optional[Any]) -> None:
    """Register (or clear, with `None`) the callback `chat_openai` attaches
    to every client it builds. See `app.llm_usage` module docstring."""
    global _usage_handler
    _usage_handler = handler


def get_usage_handler() -> Optional[Any]:
    return _usage_handler


_usage_proxy: Optional[Any] = None


def _usage_proxy_handler() -> Any:
    """Singleton callback forwarding to the CURRENTLY registered handler.

    Attached to every client unconditionally so registration order cannot
    lose calls: the worker builds its generation/critique clients once at
    startup, long before a per-order recorder registers — a directly
    attached handler would miss them entirely (it silently dropped every
    generation-stage call in the first #153 Phase A run; only lazily built
    clients were counted). The proxy resolves the handler at event time and
    no-ops when nothing is registered.
    """
    global _usage_proxy
    if _usage_proxy is None:
        from langchain_core.callbacks import BaseCallbackHandler

        class _UsageProxy(BaseCallbackHandler):
            def on_llm_end(self, response: Any, **kwargs: Any) -> None:
                handler = _usage_handler
                if handler is not None:
                    handler.on_llm_end(response, **kwargs)

        _usage_proxy = _UsageProxy()
    return _usage_proxy


# Bounds every openai_client() call so the voice-quiz hot path (TTS, Whisper,
# translation, evaluation) never inherits the OpenAI SDK's 600s default.
# ~30s covers that path's latency budget; 5s connect is generous for any
# network path. quiz-pack-api's offline generation pipeline legitimately
# needs longer calls (chat generation, image generation) — those call sites
# pass GENERATION_TIMEOUT explicitly instead of relying on this default.
DEFAULT_TIMEOUT = httpx.Timeout(30.0, connect=5.0)
GENERATION_TIMEOUT = httpx.Timeout(300.0, connect=10.0)


def _role(env_name: str, default: str) -> str:
    """Role model id, overridable via env (founder, 2026-08-06: switching any
    pipeline stage between OpenRouter and Bedrock must be a config change, not
    a code change). Read at import — Fly sets env before process start."""
    return (os.getenv(env_name) or "").strip() or default


# Logical role -> canonical (direct-provider) model id. Frontier-only for the
# generation pipeline (founder policy 2026-07-30, generation-review fix run);
# verified against the live OpenRouter catalog the same day.
# Founder 2026-12-22: new questions are written by Opus 5.6 (blind sk/en
# comparison with Opus 5.5 on the same themes: same fact-check pass rate, same
# fun rating, same price). Judges, checks, repair and translation stay on 5.5.
GEN = _role("LLM_ROLE_GEN", "claude-opus-5-6")
# Founder 2026-10-08: Opus 5.5 everywhere (blind test ≈ Fable 5.1 at ~40 % of
# the cost per new question), but a share of generation keeps running on
# Fable 5.1 so ratings can show over time which model is really better.
# Picked per order / per CLI run; provenance records the model on every
# question. GEN_ALT_SHARE=0 turns the mix off.
GEN_ALT = _role("LLM_ROLE_GEN_ALT", "claude-fable-5-1")
GEN_ALT_SHARE = float(os.getenv("GEN_ALT_SHARE") or 0.15)
CRITIQUE = _role("LLM_ROLE_CRITIQUE", "gpt-5.6-sol")
# EVAL is the serve-time answer grader (voice hot path, per-answer cost model)
# — deliberately NOT part of the 2026-07-30 frontier refresh; revisit
# separately with the founder.
EVAL = "gpt-4o-mini"
PARSE = "gpt-5.6-sol"
TRANSLATE = "claude-opus-5-5"
NORMALIZE = _role("LLM_ROLE_NORMALIZE", "gemini-3.1-pro-preview")
# #135 D9 (founder carve-out, 2026-08-03): evidence arbitration reads Tavily
# snippets against a claim — frontier-class comprehension at ~7% of the
# gemini-3.1-pro price. Family-disjoint from every blind-test generation
# candidate (Anthropic/OpenAI/Google/GLM/Kimi), so no self-preference either.
# VERIFY_MODEL env (feature_flags.verify_model) switches it back if
# verification quality drops.
VERIFY = "deepseek-v4-pro"
# #166 increment 2 (founder decision 2026-08-24): web-grounded fact-check
# with a native server-side web-search tool — D21b measured 6/6 planted-error
# recall on this pattern vs 0/6 for the Tavily+arbiter verify it replaced.
# Provider research 2026-08-26 (founder-approved swap): gpt-5-mini + the
# OpenAI Responses ``web_search`` tool beat the Sonnet 5 baseline on the
# founder reference (7/7 recall @ ~4 ¢/q vs 5/7 @ ~18 ¢/q, 40q validation).
# A ``claude*`` id routes FactVerifier back to the Anthropic path — rollback
# is ``LLM_ROLE_FACTCHECK=claude-sonnet-5``. Both paths are direct-provider
# carve-outs (no gateway serves either server-side search tool).
# 2026-12-13: OpenAI retired gpt-5-mini (404 model_not_found from 12-12, every
# custom pack order failed 0/30). Founder picked gpt-5.6-luna; 40q validation
# in docs/testing/runs/d21b-round-2026-08-18/factcheck-eval-166.
FACTCHECK = _role("LLM_ROLE_FACTCHECK", "gpt-5.6-luna")
SCORE_OPENAI = "gpt-5.6-sol"
# Second judge family. Google, not Anthropic: generation now runs on a Claude
# model, and an Anthropic judge scoring Anthropic output is the documented
# self-preference bias (generation review 2026-07-30, section C).
SCORE_GOOGLE = "gemini-3.1-pro-preview"
# Third judge family for the gate-v2 panel (#135 D7, founder-confirmed
# 2026-08-03: GPT + Gemini + a cheap Chinese frontier). DeepSeek rather than
# GLM/Kimi because those two are 5-model blind-test generation candidates —
# a judge family must stay disjoint from every possible generator.
SCORE_THIRD = "deepseek-v4-pro"
# #135 D10: round-trip answerability checker — a "smart player" proxy, cheap
# by founder approval (2026-08-03). Flash-class is deliberate: if a capable
# cheap model can't reach the answer blind, a player won't either.
ANSWERABILITY = "deepseek-v4-flash"
# #170 D7: pairwise "same fact yes/no" for the dedup gray zone (cosine
# 0.70–0.85). A one-word comprehension verdict, not a quality judge, so
# family overlap with the generator does not matter. Sonnet since the judge
# went default-on (2026-10-22): the model the 2026-10-01 replay measured, and
# the weekly job already pinned it. Rollback: LLM_ROLE_DEDUP_JUDGE=gpt-5-mini.
DEDUP_JUDGE = _role("LLM_ROLE_DEDUP_JUDGE", "claude-sonnet-5-5")
# #201: "casual player" check — estimates how many ordinary adults in the
# player's country would get an entertainment question. Sonnet, not the
# flash-class ANSWERABILITY proxy: it must know small-market (sk/cs) pop
# culture, which haiku barely does (#195 run notes).
CASUAL_PLAYER = _role("LLM_ROLE_CASUAL_PLAYER", "claude-sonnet-5-5")
EMBED = "text-embedding-3-small"
# #196 track 196.4 — offline quiz-pack-api helper roles. Each has its own env
# override so one secret rolls a single role back (topic planner + expiry used
# to borrow CRITIQUE; the rest were hardcoded OpenAI ids). Defaults are the
# winners of docs/testing/runs/offline-roles-eval-2026-10-10/ (Claude where it
# won or tied; rollback = set the env var to the previous id in the comment).
SOURCING = _role("LLM_ROLE_SOURCING", "claude-sonnet-5-5")  # was gpt-5-mini
TOPIC_PLAN = _role("LLM_ROLE_TOPIC_PLAN", CRITIQUE)  # kept: Claude less varied
EXPIRY = _role("LLM_ROLE_EXPIRY", "claude-sonnet-5-5")  # was CRITIQUE
OTDB_REWRITE = _role("LLM_ROLE_OTDB_REWRITE", "claude-haiku-5-5")  # was gpt-4o-mini
# #233: custom pack topic check before payment; serve-time, one word out.
TOPIC_CHECK = _role("LLM_ROLE_TOPIC_CHECK", "claude-haiku-5-5")
# #236: child-band pack check after generation (forbidden themes), same model.
KIDS_CHECK = _role("LLM_ROLE_KIDS_CHECK", "claude-haiku-5-5")
HINT_QUESTION = _role("LLM_ROLE_HINT_QUESTION", "gpt-4o")  # kept: Claude over-clues
SILHOUETTE_QUESTION = _role("LLM_ROLE_SILHOUETTE_QUESTION", "gpt-4o")  # kept: 2x longer
HINT_VALIDATE = _role("LLM_ROLE_HINT_VALIDATE", "claude-haiku-5-5")  # was gpt-4o-mini
# #206: "local question" label (which country a question is tied to). Sonnet,
# not haiku: it must know which sk/cs shows, people and customs are domestic,
# the same small-market knowledge CASUAL_PLAYER needs.
LOCAL_SCOPE = _role("LLM_ROLE_LOCAL_SCOPE", "claude-sonnet-5-5")
# #211: native sk/cs naturalness check (calques, empty home hooks) + proposed
# rewrite. Opus: the rewrite may replace a live question once the founder's
# blind pairs approve it, so it must write the best Slovak/Czech we have.
NATURALNESS = _role("LLM_ROLE_NATURALNESS", "claude-opus-5-5")


def pick_generation_model(rand=random.random) -> str:
    """GEN, or GEN_ALT for a ``GEN_ALT_SHARE`` fraction of calls (see above)."""
    return GEN_ALT if GEN_ALT and rand() < GEN_ALT_SHARE else GEN


# Direct model id -> OpenRouter slug. Confirmed served via OpenRouter in the
# Phase 0 spike (see docs/issues/issue-53-openrouter-llm-gateway.md). Audio and
# image models are intentionally absent: OpenRouter does not serve them, so
# those call sites use ``direct=True`` and never hit this table.
# ``bedrock:``-prefixed ids never hit this table either (verbatim passthrough).
_REMAP_OPENROUTER = {
    "gpt-4o": "openai/gpt-4o",
    "gpt-4o-mini": "openai/gpt-4o-mini",
    "gpt-4.1": "openai/gpt-4.1",
    "gpt-4.1-mini": "openai/gpt-4.1-mini",
    # 2026-07-30 generation-review refresh — frontier stack. Slugs verified
    # live against the OpenRouter catalog on 2026-07-30.
    "claude-fable-5": "anthropic/claude-fable-5",
    # Founder 2026-10-08: successors (blind test picked Fable 5.1 for GEN;
    # translation moves to Opus 5.5, ~20 % cheaper). Slugs verified live.
    "claude-fable-5-1": "anthropic/claude-fable-5.1",
    "claude-opus-5-5": "anthropic/claude-opus-5.5",
    "claude-opus-5-6": "anthropic/claude-opus-5.6",
    # #196 track 196.4 offline helper roles (only reached without
    # ANTHROPIC_API_KEY; with it, Claude ids go to the Anthropic API).
    "claude-sonnet-5-5": "anthropic/claude-sonnet-5.5",
    "claude-haiku-5-5": "anthropic/claude-haiku-5.5",
    "gpt-5.6-sol": "openai/gpt-5.6-sol",
    "claude-sonnet-4-6": "anthropic/claude-sonnet-4.6",
    # Serve-time question translation (quiz-agent TranslationService, 2026-07-30
    # review); slug verified live against the OpenRouter catalog on 2026-07-30.
    "claude-opus-5": "anthropic/claude-opus-5",
    # Superseded #72 Phase-6 candidates (kept so historical provenance rows and
    # ad-hoc reruns still resolve; the 2026-07-30 founder decision "always the
    # best models" replaced the cheap-tier blind test as the selection route).
    "claude-opus-4-8": "anthropic/claude-opus-4.8",
    "gemini-3.1-pro-preview": "google/gemini-3.1-pro-preview",
    "kimi-k2.6": "moonshotai/kimi-k2.6",
    "glm-5.2": "z-ai/glm-5.2",
    # #135 D1 blind-test candidates + D7/D9/D10 cheap-frontier roles. Slugs
    # verified live against the OpenRouter catalog on 2026-08-03.
    "glm-5.1": "z-ai/glm-5.1",
    "kimi-k3": "moonshotai/kimi-k3",
    "deepseek-v4-pro": "deepseek/deepseek-v4-pro",
    "deepseek-v4-flash": "deepseek/deepseek-v4-flash",
    "gemini-2.5-flash": "google/gemini-2.5-flash",
    # #170 D7 DEDUP_JUDGE role. FACTCHECK uses the same id but on the direct
    # Responses API (server-side web_search); the plain chat verdict here can
    # ride the gateway.
    "gpt-5-mini": "openai/gpt-5-mini",
    "text-embedding-3-small": "text-embedding-3-small",
}

# Friendly aliases for OpenRouter org prefixes that read awkwardly raw.
_PROVIDER_ALIASES = {"moonshotai": "moonshot"}

# Model families that reject OpenAI-style sampling params (temperature/top_p)
# with a 400. Claude 5-class rejects them outright (verified on the translator,
# 2026-07-30: "claude-opus-5 rejects sampling params"); OpenAI's gpt-5
# reasoning family only accepts the default temperature. ``chat_model()``
# silently drops the params for these so call sites can keep passing their
# historical temperatures without per-model branching.
_NO_SAMPLING_PARAMS_PREFIXES = (
    "claude-fable-5",
    "claude-opus-5",
    "claude-sonnet-5",
    # Claude Haiku 5.5 rejects non-default sampling values too (claude-api
    # reference, 2026-10-06).
    "claude-haiku-5",
    "gpt-5",
)


def is_bedrock_model(model_id: str) -> bool:
    """True when ``model_id`` names a Bedrock model (``bedrock:`` prefix)."""
    return model_id.startswith(BEDROCK_PREFIX)


def _strip_bedrock_prefix(model_id: str) -> str:
    return model_id[len(BEDROCK_PREFIX) :] if is_bedrock_model(model_id) else model_id


def is_session_model(model_id: str) -> bool:
    """True when ``model_id`` runs on the Claude Code subscription (``session:``)."""
    return model_id.startswith(SESSION_PREFIX)


# #169 — prod id → subscription tier under ``LLM_GATEWAY=session``. Claude ids
# map 1:1; non-Claude ids map by *class* (founder 2026-09-02: everything on
# Claude, as cheap as the role allows). gpt-5-mini is the web-grounded
# FACTCHECK role → sonnet (haiku is a candidate once validated on the #166
# 7-error reference); deepseek-v4-flash is the deliberately flash-class
# ANSWERABILITY proxy (#135 D10) → haiku. Anything else is frontier class →
# opus. ``LLM_SESSION_MAP="gpt-5-mini=haiku,..."`` overrides per id.
_SESSION_ALIAS_FOR_ID = {
    "claude-fable-5": "fable",
    "claude-fable-5-1": "fable",
    "claude-opus-5": "opus",
    # Pinned ids, not the floating ``opus`` alias: on 2026-12-22 the alias had
    # moved to Opus 5.6, so runs labelled 5.5 were written by 5.6.
    "claude-opus-5-5": "claude-opus-5-5",
    "claude-opus-5-6": "claude-opus-5-6",
    "claude-sonnet-5": "sonnet",
    "gpt-5-mini": "sonnet",
    "gpt-5.6-luna": "sonnet",  # FACTCHECK since 2026-12-13
    "deepseek-v4-flash": "haiku",
    # Frontier-class judges/critique/normalize (mostly OFF in prod defaults).
    "gpt-5.6-sol": "opus",
    "gemini-3.1-pro-preview": "opus",
    "deepseek-v4-pro": "opus",
}
# Non-chat ids stay on OpenAI even in session mode (embeddings/audio/image
# have no subscription equivalent — founder carve-out).
_NON_CHAT_ID_MARKERS = (
    "text-embedding",
    "whisper",
    "tts",
    "transcribe",
    "gpt-image",
    "dall-e",
)
_session_map_warned: set[str] = set()


def _session_map_override() -> dict[str, str]:
    raw = os.getenv("LLM_SESSION_MAP") or ""
    pairs = (item.split("=", 1) for item in raw.split(",") if "=" in item)
    return {k.strip(): v.strip() for k, v in pairs}


def session_model_for(model_id: str) -> str:
    """``LLM_GATEWAY=session`` resolution of a chat model id (see table above)."""
    if is_session_model(model_id) or any(m in model_id for m in _NON_CHAT_ID_MARKERS):
        return model_id
    bare = _strip_bedrock_prefix(model_id)
    alias = _session_map_override().get(model_id) or _SESSION_ALIAS_FOR_ID.get(bare)
    if alias is None:
        lowered = bare.lower()
        for tier in ("haiku", "sonnet", "opus", "fable"):
            if tier in lowered:
                alias = tier
                break
    if alias is None:
        alias = "opus"
        if model_id not in _session_map_warned:
            _session_map_warned.add(model_id)
            logger.warning(
                "session gateway: no tier mapping for %r -> session:opus "
                "(frontier default; override via LLM_SESSION_MAP)",
                model_id,
            )
    return SESSION_PREFIX + alias


def chat_available(model_id: str) -> bool:
    """Whether ``chat_model(model_id)`` can reach its provider right now.

    Mirrors ``chat_openai``'s routing: ``bedrock:``/``session:`` ids and the
    session gateway need no provider key here; a Claude id with
    ``ANTHROPIC_API_KEY`` goes direct; everything else needs the active
    gateway's key. Lets fail-safe call sites skip a call they cannot make
    instead of logging a provider error per item.
    """
    if is_bedrock_model(model_id) or is_session_model(model_id) or gateway() == SESSION:
        return True
    if anthropic_route.routes_to_anthropic(model_id):
        return True
    return bool(_base_url_and_key(direct=False)[1])


def supports_sampling_params(model_id: str) -> bool:
    """Whether the model accepts ``temperature``/``top_p`` (see prefix list)."""
    if is_session_model(model_id):
        return False  # ``claude -p`` exposes no sampling params
    bare = _strip_bedrock_prefix(model_id)
    # Bedrock ids look like "anthropic.claude-fable-5-…" / "us.anthropic.…";
    # match the family anywhere in the id, not just as a prefix.
    return not any(prefix in bare for prefix in _NO_SAMPLING_PARAMS_PREFIXES)


def provider_for_model(model_id: str) -> str:
    """Best-effort model owner/brand for provenance.

    Returns e.g. ``"openai"`` | ``"anthropic"`` | ``"google"`` | ``"moonshot"``.
    The OpenRouter slug prefix in ``_REMAP_OPENROUTER`` is the single source of
    truth; for unmapped/direct/bedrock ids we infer from the id shape. Without
    this the generator hardcodes ``"openai"`` and Gemini/Kimi/Claude rows are
    all mislabelled, defeating the point of recording the model (issue #72 —
    distinguish question sources).
    """
    if is_session_model(model_id):
        return "anthropic"
    bare = _strip_bedrock_prefix(model_id)
    slug = _REMAP_OPENROUTER.get(bare, bare)
    if "/" in slug:
        org = slug.split("/", 1)[0]
        return _PROVIDER_ALIASES.get(org, org)
    lowered = bare.lower()
    if "claude" in lowered:
        return "anthropic"
    if "gemini" in lowered:
        return "google"
    if "kimi" in lowered:
        return "moonshot"
    if "nova" in lowered:
        return "amazon"
    if "deepseek" in lowered:
        return "deepseek"
    if "mistral" in lowered or "pixtral" in lowered:
        return "mistral"
    return "openai"


def gateway() -> str:
    """Active gateway, read fresh each call so tests/env flips take effect."""
    value = os.getenv("LLM_GATEWAY", DIRECT).strip().lower()
    if value == MIXED:
        missing = [k for k in _MIXED_KEYS if not (os.getenv(k) or "").strip()]
        if missing:
            raise RuntimeError(
                f"LLM_GATEWAY=mixed needs {' and '.join(missing)} — refusing to "
                "route Claude or the other models through another provider."
            )
        return OPENROUTER
    if value not in (DIRECT, OPENROUTER, SESSION):
        raise ValueError(
            f"LLM_GATEWAY must be {DIRECT!r}, {OPENROUTER!r}, {SESSION!r} or "
            f"{MIXED!r}, got {value!r}"
        )
    return value


def resolve_model(model_id: str) -> str:
    """Translate a direct-provider model id to the active gateway's slug.

    In ``direct`` mode this is the identity. In ``openrouter`` mode known ids
    get their OpenRouter slug; an unknown id passes through unchanged so a
    caller can always force a specific slug. ``bedrock:`` ids are never
    remapped — they identify the provider and exact model in one string.
    """
    if is_session_model(model_id):
        return model_id
    active = gateway()
    if active == SESSION:
        return session_model_for(model_id)  # bedrock: ids map too (no AWS spend)
    if is_bedrock_model(model_id):
        return model_id
    if active == OPENROUTER:
        return _REMAP_OPENROUTER.get(model_id, model_id)
    return model_id


def _base_url_and_key(direct: bool) -> tuple[Optional[str], Optional[str]]:
    """(base_url, api_key) for the OpenAI-compatible client.

    ``direct=True`` forces canonical OpenAI (audio/image, which OpenRouter
    cannot serve). Otherwise the active gateway decides. A ``None`` base_url
    lets the SDK use its default endpoint; a ``None`` key lets the SDK read the
    provider's env var, preserving today's behavior exactly.
    """
    # ``session`` behaves like ``direct`` here: the OpenAI SDK client only
    # serves what the subscription cannot (embeddings, audio, image).
    if direct or gateway() in (DIRECT, SESSION):
        return None, os.getenv("OPENAI_API_KEY")
    return OPENROUTER_BASE_URL, os.getenv("OPENROUTER_API_KEY")


def openai_client(
    *,
    async_: bool = False,
    direct: bool = False,
    timeout: Union[httpx.Timeout, float, None] = DEFAULT_TIMEOUT,
) -> Union[OpenAI, AsyncOpenAI]:
    """Native OpenAI-SDK client pointed at the active gateway (or forced direct).

    Use ``direct=True`` for audio (TTS/Whisper) and image generation, which
    OpenRouter does not serve. ``timeout`` defaults to ``DEFAULT_TIMEOUT``
    (~30s) so the voice hot path never inherits the SDK's 600s default; call
    sites that legitimately run long (offline generation) should pass
    ``GENERATION_TIMEOUT`` or another explicit override.
    """
    base_url, api_key = _base_url_and_key(direct)
    cls = AsyncOpenAI if async_ else OpenAI
    return cls(api_key=api_key, base_url=base_url, timeout=timeout)


def anthropic_client(*, timeout: Union[httpx.Timeout, float, None] = None):
    """Native async Anthropic SDK client (#166 increment 2, FACTCHECK role).

    Anthropic's server-side ``web_search`` tool is not served by any
    OpenAI-compatible gateway, so — like audio/image (``direct=True``) —
    this capability stays on the canonical provider regardless of
    ``LLM_GATEWAY``. The SDK reads ``ANTHROPIC_API_KEY`` from the
    environment; call sites never touch the key (contract #53).

    Lazy import: the ``anthropic`` package is a quiz-pack-api dependency
    only — quiz-agent imports this module without it installed. Fails loud
    when missing, mirroring the Bedrock path.
    """
    try:
        from anthropic import AsyncAnthropic
    except ImportError as exc:  # pragma: no cover - exercised via unit test stub
        raise RuntimeError(
            "anthropic_client() requires the 'anthropic' package. Add it to "
            "this app's dependencies (and the Dockerfile pip list, per "
            "memory project_dockerfile_drift)."
        ) from exc

    # GENERATION_TIMEOUT bounds (#139: no unbounded hangs) — a web-grounded
    # fact-check turn runs several server-side searches, so the hot-path
    # DEFAULT_TIMEOUT is too tight.
    return AsyncAnthropic(timeout=timeout if timeout is not None else 300.0)


def _chat_bedrock(model_id: str, **kwargs):
    """LangChain ``ChatBedrockConverse`` for a ``bedrock:`` model id.

    Lazy import: ``langchain-aws`` is only required where Bedrock ids are
    actually configured (quiz-pack-api). Fails loud when the dependency or
    AWS credentials are missing — a Bedrock-configured environment without
    working AWS access is a config error, not a fallback case.
    """
    try:
        from langchain_aws import ChatBedrockConverse
    except ImportError as exc:  # pragma: no cover - exercised via unit test stub
        raise RuntimeError(
            "Model id uses the 'bedrock:' prefix but langchain-aws is not "
            "installed. Add langchain-aws to this app's dependencies (and the "
            "Dockerfile pip list, per memory project_dockerfile_drift)."
        ) from exc

    if not (
        os.getenv("AWS_ACCESS_KEY_ID")
        or os.getenv("AWS_PROFILE")
        or os.getenv("AWS_ROLE_ARN")
        or os.getenv("AWS_CONTAINER_CREDENTIALS_RELATIVE_URI")
    ):
        raise RuntimeError(
            "Model id uses the 'bedrock:' prefix but no AWS credentials are "
            "configured (AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY). Set them "
            "before selecting a Bedrock model — there is no silent fallback."
        )

    import botocore.config

    region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION") or "us-east-1"
    # botocore's 60s read default is too short for pack-generation batches
    # (observed 2026-08-06: kimi-k2.5 Converse ReadTimeoutError killed order
    # 7dbef479). Mirror GENERATION_TIMEOUT's bounds — still finite (#139: no
    # unbounded hangs), just sized for long generation calls.
    bedrock_config = botocore.config.Config(connect_timeout=10, read_timeout=300)
    # Bedrock's per-model default output cap (~8k for kimi-k2.5) silently
    # truncates large generation batches mid-JSON — a 58-question v2_cot
    # batch died at ~34k chars on the default cap and again at ~68k chars on
    # a 16384 cap (order 7dbef479, 2026-08-06). The OpenAI path leaves
    # max_tokens unset and gets the model maximum; mirror that intent with an
    # explicit high bound (all three pipeline models accept 32768, probed
    # live 2026-08-06).
    kwargs.setdefault("max_tokens", 32768)
    return ChatBedrockConverse(
        model=_strip_bedrock_prefix(model_id),
        region_name=region,
        config=bedrock_config,
        **kwargs,
    )


def chat_openai(model: str, **kwargs):
    """LangChain chat model pointed at the active gateway.

    ``model`` is a direct-provider id (remapped to the gateway slug) or a
    ``bedrock:<model-id>`` string (routed to ``ChatBedrockConverse``).
    Sampling params (``temperature``/``top_p``) are dropped for model families
    that reject them (Claude 5-class, gpt-5 reasoning family) so call sites
    keep their historical signatures. Name kept from #53 for call-site
    compatibility even though it can now return a non-OpenAI client.

    #139: when the caller passes no ``timeout``/``request_timeout``, the
    ``ChatOpenAI`` path defaults to ``GENERATION_TIMEOUT``. LangChain's own
    default is an *explicit* ``timeout=None`` handed to the OpenAI SDK, which
    (unlike the omitted-arg sentinel) disables httpx timeouts entirely — a
    stalled connection then hangs the caller forever, which is how a pack
    order died with zero diagnostics on 2026-08-03. The Bedrock path keeps
    boto3's own bounded connect/read defaults.
    """
    if gateway() == SESSION:
        model = session_model_for(model)  # #169: every chat role → subscription
    if not supports_sampling_params(model):
        kwargs.pop("temperature", None)
        kwargs.pop("top_p", None)

    # #153 Phase 0.5 — always attach the usage proxy so per-call token usage
    # reaches whichever recorder is registered AT CALL TIME (see
    # `_usage_proxy_handler` for why construction-time attachment loses the
    # worker's startup-built clients). No-op at event time when nothing is
    # registered.
    callbacks = list(kwargs.get("callbacks") or [])
    proxy = _usage_proxy_handler()
    if proxy not in callbacks:
        callbacks.append(proxy)
    kwargs["callbacks"] = callbacks

    if is_bedrock_model(model):
        return _chat_bedrock(model, **kwargs)
    if is_session_model(model):
        return _chat_session(model, **kwargs)
    # #196: Claude ids go straight to the Anthropic API (Max credit) when a key
    # is set; without one they keep the OpenAI-compatible route below.
    if anthropic_route.routes_to_anthropic(model):
        return anthropic_route.chat_anthropic(
            model, default_timeout=GENERATION_TIMEOUT.read, **kwargs
        )
    if anthropic_route.is_claude_model(model):
        anthropic_route.log_route(model, f"{gateway()} (ANTHROPIC_API_KEY unset)")

    from langchain_openai import ChatOpenAI

    if "timeout" not in kwargs and "request_timeout" not in kwargs:
        kwargs["timeout"] = GENERATION_TIMEOUT

    base_url, api_key = _base_url_and_key(direct=False)
    return ChatOpenAI(
        model=resolve_model(model),
        api_key=api_key,
        base_url=base_url,
        **kwargs,
    )


def _chat_session(model_id: str, **kwargs):
    """``ChatClaudeSession`` for a ``session:`` id (#169) — ``claude -p`` transport.

    Lazy import: ``langchain-core`` is a quiz-pack-api dependency only.
    ``timeout``/``request_timeout`` (httpx.Timeout or seconds) collapse to
    the subprocess deadline; sampling params were already dropped by
    ``chat_openai`` (``supports_sampling_params`` is False for session ids).

    ``LLM_SESSION_TIMEOUT`` (seconds) overrides that deadline. Call sites size
    their timeout for the HTTP API, but ``claude -p`` is a materially slower
    transport: measured 2026-09-02, one #167 fact-first batch (30 questions,
    36.7k in / 38.7k out) takes **412 s** on ``session:fable`` and so dies on
    the 300 s ``GENERATION_TIMEOUT`` every time, whatever the fact-pool size.
    Unset = today's behaviour exactly; it is a transport belt, never a quality
    gate, and the stage belt (``STAGE_TIMEOUT_SECONDS``) still caps the stage.
    """
    from .session_cli import ChatClaudeSession, session_alias

    raw_timeout = kwargs.pop("timeout", None) or kwargs.pop("request_timeout", None)
    if isinstance(raw_timeout, httpx.Timeout):
        timeout = raw_timeout.read or GENERATION_TIMEOUT.read
    elif isinstance(raw_timeout, (int, float)):
        timeout = float(raw_timeout)
    else:
        timeout = GENERATION_TIMEOUT.read
    override = os.getenv("LLM_SESSION_TIMEOUT")
    if override:
        timeout = float(override)
    return ChatClaudeSession(alias=session_alias(model_id), timeout=timeout, **kwargs)


# Explicit alias for new call sites; ``chat_openai`` remains for existing ones.
chat_model = chat_openai


def message_text(message) -> str:
    """Text content of a LangChain chat response.

    ``ChatBedrockConverse`` may return ``content`` as a list of blocks rather
    than a plain string; flatten to the concatenated text parts so call sites
    stay provider-agnostic.
    """
    content = message.content
    if isinstance(content, str):
        return content
    return "".join(
        block.get("text", "") if isinstance(block, dict) else str(block)
        for block in content
    )
