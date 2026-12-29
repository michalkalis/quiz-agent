"""Advanced question generator with multi-stage quality pipeline.

This implements:
1. Chain of Thought reasoning during generation
2. Best-of-N selection with LLM judge
3. Multi-stage critique → regenerate loop
4. Quality metadata tracking
"""

import asyncio
import json
import logging
import re
from contextvars import ContextVar
from typing import List, Optional, Dict, Any, Literal
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field, ValidationError

from quiz_shared.llm import factory as llm_factory

import os

from quiz_shared.models.question import GenerationProvenance, Question
from .classification import CATEGORIES
from .prompt_builder import PromptBuilder, STRUCTURED_MCQ_FORMAT_NOTE
from . import inline_options
from .mcq_answer import resolve_mcq_answer
from .pattern_routing import verification_mode
from .examples import example_corpus_path
from ..scoring.multi_model_scorer import resolve_correct_answer
from .. import audience as order_audience
from .. import feature_flags

logger = logging.getLogger(__name__)


def is_output_blocked(exc: BaseException) -> bool:
    """The provider refused to return what the model wrote (Anthropic answers
    400 "Output blocked by content filtering policy"). Matched on the message:
    it is the only thing that tells it from a malformed request."""
    return "blocked by content filtering" in str(exc).lower()


# #192 — the per-order prompt tail (player's request + output language,
# `prompt_builder.order_brief_section`). Set for the duration of one
# `generate_questions` call and read in `_build_batch_prompt`, so every LLM
# call the order fans out into (open slice, best-of-N batch, MCQ sub-batches)
# carries it; a ContextVar keeps concurrent orders on one generator apart.
_ORDER_BRIEF: ContextVar[str] = ContextVar("order_brief", default="")
# #236 — the order's audience (`app.audience`), carried the same way. A child
# band swaps the generic (direct) prompt for its kids variant; None/"adults"
# leave every prompt exactly as before.
_ORDER_AUDIENCE: ContextVar[Optional[str]] = ContextVar("order_audience", default=None)

# #236 — prompt_version stamped on questions written with the kids template.
KIDS_PROMPT_VERSION = "direct_kids_v1"

# #261 (founder 2026-12-13, `GEN_PLAIN_STEM`, on by default): testers found the
# questions overcomplicated — a story or fun fact in front of the actual
# question. Since 2026-12-29 the founder wants every question asked directly, with
# no decoration and nothing untrue (docs/PRODUCT.md). One block,
# appended LAST to every adult prompt (direct, fact-first, entertainment, MCQ
# sub-batches) so it outranks the reveal/footholds/house-style wording above
# it. The open puzzle slice and the kids prompt keep their own shape.
# Bump the version whenever the text changes; it is stamped on provenance.
PLAIN_STEM_VERSION = "2026-12-29"
_PLAIN_STEM_SECTION = """

## PLAIN QUESTION RULE (overrides everything above about how `question` is worded)

Players find decorated questions tiring: a story, a fun fact or a colourful image around the actual question. The `question` field just asks:
- ONE sentence that asks the thing directly. Aim for 15 words or fewer; 18 words is the hard limit.
- No decoration: no comparisons or "as if" images, no mood words ("legendary", "surprisingly", "famous"), no scenes, no teasers, no talking to the player ("Can you guess", "Imagine", "If you could").
- Every word of the question is literally true. No figurative claims ("this singer advises you to stay calm"), no exaggeration, no joke that a listener could take as a fact.
- Keep a detail only when the question would have more than one right answer or could not be understood without it. Test each one: take it out; if the same single answer is still right, it stays out.
- Only when that needed detail does not fit into one sentence may a short context sentence come before the question: at most two short sentences and 22 words in total, and at most one in five questions of the batch. Never for variety or to make the question more interesting.
- Anything longer is thrown away: one sentence over 18 words, two sentences over 22 words, or three sentences. So are context questions beyond the one-in-five share.
- No reveal or riddle framing, no "what am I", no question that only makes sense after a story ("Which one?", "What is it?").
- An interesting fact worth knowing goes into `explanation` (1–2 spoken sentences, as before), never into the question.
- The question still must not give the answer away, and exactly one answer must be correct. If the plain question would be ambiguous, add the smallest qualifier (a year, a country, "the original singer"), not a story.
- This overrides the instructions above about reveals, surprise, footholds, creative shapes, setup sentences and the longer example questions. Surprise now comes from which fact you pick and from the explanation, not from the wording of the question. Everything else above still applies: topics, output language, answers, MCQ options and the response format.

Not: "What cheerful yellow fruit, loved by monkeys, is botanically a berry?"
Instead: "Which long yellow fruit is botanically a berry?"
Not: "Stranger Things' fourth season sent Running Up That Hill, a 1985 song, back to the top of the world charts in 2022. Which British singer originally recorded it?"
Instead: "Which singer recorded Running Up That Hill?" (Kate Bush), with the explanation: "Stranger Things brought the 1985 song back to the top of the world charts in 2022."
"""

# #238 (`GEN_CHECKED_CLAIMS`, on by default since the founder approved the
# comparison run on 2026-12-20): the 2026-12 subscription fact-check pulled 746 of 4,207 approved
# questions; 550 for a claim in the explanation and 172 for a context claim in
# the question, while the answer itself was almost always right. The writer
# has no source in front of it, so the rule asks for restraint instead:
# nothing beyond what it is as sure of as of the answer. Appended LAST to
# every prompt (kids and open included), after the plain-question rule.
# Bump the version whenever the text changes; it is stamped on provenance.
CHECKED_CLAIMS_VERSION = "2026-12-18"
_CHECKED_CLAIMS_SECTION = """

## CHECKED CLAIMS RULE (overrides everything above about what `explanation` may say)

After you write, a fact-checker reads every sentence against a source: the question, the options, the answer AND the explanation. In the last audit one question in six was pulled, and in three cases out of four the answer was right: the question died on a side detail in the explanation or in a context sentence. A plain explanation that is true beats a colourful one that is nearly true.
- `explanation` says why the answer is the answer, with facts you are as sure of as of the answer itself. If that takes one sentence, write one sentence. Never add a second fun fact to fill the space.
- Every detail is a claim that gets checked: a number, a year, a name, a title, a place, a cause ("because", "which is why"), a count or an order ("the second", "three times", "for 20 years"). Keep a detail only if you would stake the whole question on it. If you are reaching or half-remembering, leave it out; do not replace it with a vaguer guess.
- No "first", "only", "oldest", "largest", "most", "never", "always", "still", "to this day" unless that is the well-documented fact the question is built on.
- No figures that change or that you cannot date: view and sales counts, rankings, current records, prices, "currently", "recently", "this year".
- No embellishment presented as fact: no invented scene, quote, motive, reaction or anecdote, no "legend has it".
- Mind near-twins: works, people and places with similar names, original versus remake, a nomination versus a win, a founding versus an opening.
- The same holds for a context sentence in `question` and for every MCQ option.
- Writing in a language other than English: state exactly the facts you would state in English. Add nothing local you are not certain of: no local title, dubbing actor, local release or broadcast date, local record or local name of a thing.
- Everything else above still applies; an explanation is still 1-2 spoken sentences and must not just repeat the answer.

Not: "Giorgio Moroder won his second Oscar for the song, recorded in one afternoon, and it remains the best-selling film single ever."
Instead: "Giorgio Moroder wrote the song for the film and won the Oscar for best original song with it."
"""

try:
    from ..sourcing.models import Fact
except ImportError:
    Fact = None  # sourcing package not installed


# Stable id for the current ("fun") generation pipeline, stamped on every
# question's provenance so rows from this flow stay distinguishable from legacy
# imports and older runs even if a model id later repeats (issue #72 —
# distinguish question sources). Bump when the flow materially changes.
GENERATION_FLOW = "fun-redesign-72"


# Issue #76 F-3a — category→prompt-file registry for the fact-first dispatch.
# A category listed here gets its own generation prompt (a fact-first variant of
# v3); `_build_batch_prompt` selects the matching builder over the generic v3 one
# for an order whose category is registered. General map, not an entertainment
# special-case, so kids/themed register later by adding one line — no new branch
# (decisions 3, 2d). An unregistered category falls through to v3 unchanged.
_CATEGORY_PROMPT_FILES = {
    # #167 (D3): v2 is the live entertainment template. v1
    # (question_generation_entertainment.md) is deliberately kept on disk as a
    # one-line rollback — change this value back, nothing else.
    "entertainment": "question_generation_entertainment_v2.md",
    # #162 (gen-review D15): the kids safety/age template finally has a call
    # site — a `category="kids"` order previously fell through to generic v3
    # with zero child-safety rules.
    "kids": "question_generation_kids.md",
}

# 2026-07-30 (generation review A2) — every fact-first template must carry
# every injection placeholder. A missing one silently disables quality
# machinery: entertainment shipped without `{craft_guards_section}`, so the
# #99 guards were a no-op for every entertainment order even with the flag on.
# Checked at generator construction so a broken template fails the app at
# boot, not mid-order.
_REQUIRED_FACT_FIRST_PLACEHOLDERS = (
    "{facts_section}",
    "{escape_hatch_section}",
    "{craft_guards_section}",
    "{mcq_patterns_section}",
    "{response_format_section}",
    "{process_header}",
)

# Splits the cacheable static prefix (role, contract, patterns, order specs)
# from per-call dynamic content (gold/anti-pattern examples, fact slice, MCQ
# pattern pin, count). Under the OpenRouter gateway with an Anthropic
# generation model the static half is sent as a `cache_control` block — the
# five concurrent MCQ sub-batch calls share one prefix, and any sequential
# reuse (top-up, follow-up order) reads it from cache instead of re-paying
# for it (generation review section B). Other providers just get the marker
# stripped; static-first ordering still helps their implicit prefix caching.
# Examples moved BELOW this marker deliberately (founder call, 2026-08):
# per-call example rotation beats within-order prompt-cache stability, so
# `excellent_examples`/`bad_examples_section` are resampled fresh on every
# LLM call instead of being pinned once per order.
CACHE_BREAKPOINT_MARKER = "<!--CACHE_BREAKPOINT-->"

# #135 D5 (founder, 2026-08-03) — default batch composition: ~80% free-text /
# ~20% MCQ. Rendered into `{mcq_patterns_section}` as a soft target for
# non-emphasis orders; MCQ-emphasis orders keep their hard ≥7/10 quota.
MCQ_TARGET_FRACTION = 0.2


# Issue #72 — per-question source attribution. Tokeniser for matching a
# generated question back to the specific source Fact it was built from, so each
# question cites its OWN fact's URL instead of the whole pack inheriting one
# global URL (the "every question looks military" misattribution). The small
# stopword set keeps the overlap score driven by content words, not glue words.
_SOURCE_MATCH_STOPWORDS = frozenset({
    "the", "and", "for", "with", "from", "are", "was", "were", "been", "its",
    "this", "that", "these", "those", "which", "who", "what", "when", "where",
    "how", "why", "than", "then", "into", "about", "over", "after", "before",
    "more", "most", "some", "any", "all", "one", "two", "first", "also", "has",
    "have", "had", "but", "not", "you", "your", "they", "their", "them",
    # #231: Ukrainian glue words, so Cyrillic overlap is also driven by content.
    "хто", "що", "яка", "який", "яке", "які", "якого", "коли", "де", "як",
    "чому", "цей", "ця", "це", "ці", "для", "від", "про", "при", "або", "але",
    "його", "вона", "вони", "був", "була", "було", "були", "між", "після",
    "перед", "понад", "також", "один", "одна", "перший", "першим",
})


def _content_tokens(*texts: object) -> set[str]:
    """Lowercased content tokens (len >= 3, stopwords removed), letters of any
    alphabet (#231: Cyrillic Ukrainian; ASCII text tokenizes as before).

    The match key for `_best_matching_fact`: shared content words between a
    question and a fact signal that the question was built from that fact.
    """
    tokens: set[str] = set()
    for text in texts:
        if not text:
            continue
        for raw in re.findall(r"[^\W_]+", str(text).lower()):
            if len(raw) >= 3 and raw not in _SOURCE_MATCH_STOPWORDS:
                tokens.add(raw)
    return tokens


# Issue #72 P2.2 (Lever B / RC-5) — the v3 escape hatch. Dormant unless the
# `V3_ESCAPE_HATCH` flag is on. v3's hard rule ("rely ONLY on source facts,
# never your own knowledge") leaves no room for a surprising *angle*, which is
# why output stays "prvoplánové". This loosens the rule for the *framing* only
# — the core factual claim (the answer) must still trace to a source fact, so
# grounding (the reason v3 exists) is preserved. Begins with a blank line so it
# appends cleanly to the grounding rule of THE CONTRACT; empty when the flag is
# off keeps flag-off output byte-identical. Fully revertible (flip the flag
# off). Wording is direction-neutral ("provided source facts") because the
# static-first template ordering (2026-07-30) places the facts BELOW this rule.
_V3_ESCAPE_HATCH_SECTION = """

   **Escape Hatch: A Surprising Angle (the answer still traces to a source).** You MAY draw a surprising *angle, comparison, or framing* from your own general knowledge to make a question more engaging — on **one strict condition: the core factual claim (the answer the player must reach) still traces to one of the provided source facts.** Use general knowledge for the *angle*, never for the *answer*. NOT allowed: an answer whose correctness depends on a fact that is not in the SOURCE FACTS list — if the angle only works with an unsourced fact, drop it. When you use this, `source_excerpt` must still confirm the answer."""


# Issue #72 Phase 3 / 2026-07-30 consolidation — founder-calibrated CRAFT
# GUARDS, injected only when `GEN_CRAFT_GUARDS` is on. The RULES themselves
# moved into THE CONTRACT (always on, deduplicated — generation review
# section B); what stays behind the flag are the founder's worked
# illustrations and carve-outs, which are the calibration data the contract's
# terse rules can't carry. Calibration: founder rating sessions 2026-07-09/10
# and #99 G3 blind-rating 2026-07-15; examples verbatim from those sessions.
_V3_CRAFT_GUARDS_SECTION = """

**Craft guards — founder-calibrated illustrations (apply together with the guidance above):**

- **Stem leak** (hard rule 2). BAD: "The myth that Napoleon was short came from British wartime propaganda. Which country's cartoonists spread it?" → "Britain" — the stem already says it. Re-read every stem as the player: any word handing over the answer → rewrite.
- **Deductive giveaway** (hard rule 2). BAD: "every British tank has a built-in boiling vessel — what beverage is it designed to make?" → tea (British + beverage: the stereotype answers for you). BAD: "the only U.S. state made up of two distinct peninsulas" → Michigan (the frame is a lookup key). BAD: "a Renaissance genius sketched a diving suit… who designed it?" → Leonardo da Vinci (famous-inventor reputation). Fix: ask about the surprising detail instead of the identity the frame gives away.
- **Clue pile** (spoken clarity). BAD: "known for its ancient empire, iconic amphitheater, gladiators…" — one sharp hook, never a list of properties.
- **Unanchored referent** (spoken clarity). BAD: "a citizen called a 'hippeus' owned which animal?" (term never glossed); a temperature record with no year or era; "appear the same size" with no vantage point. Context evicted from the answer by the word cap lands in the stem as a NEUTRAL anchor — never as a category hint, never dropped entirely.
- **Telegraphed T/F → transform** (batch variety). "St Andrews originally had 22 holes — true or false?" becomes "How many holes did the Old Course at St Andrews originally have?" with options.
- **Convoluted stem** (spoken clarity). BAD: "you're never more than six miles from a body of water" — double condition in imperial units; forces a second listen.
- **Answer context payoff** (spoken clarity). `explanation` is read aloud after the reveal: 1–2 sentences of genuinely interesting context (where, how big, why surprising) — never empty, never a restatement.

**Carve-outs — do NOT over-apply the guidance:**

- An **estimable numeric is a GOOD open question**: heart beats per day — count your pulse and multiply. Avoid only numerics with no reasoning path.
- An **iconic source figure may keep imperial in parentheses**: "100 °F (38 °C)".
- **Exact years are right** when the year IS the question (`year_guess`) and in every entertainment date anchor."""


class MCQQuestionItem(BaseModel):
    """One structured multiple-choice question (#42 task 42.25).

    Mirrors the subset of ``Question`` fields the generation LLM must fill
    for an MCQ. ``type`` is a fixed ``Literal`` so the model cannot fall
    back to free-form ``text`` — the v3 template's ``possible_answers:
    null`` example was the root cause of the collapsed MCQ yield (2/13).
    Binding this via ``with_structured_output`` turns the contract into a
    parse-time guarantee that prompt instructions alone could not enforce.
    """

    question: str = Field(..., description="The question text")
    possible_answers: Dict[str, str] = Field(
        ...,
        description="Answer options keyed by letter, e.g. {'a': 'True', 'b': 'False'}",
    )
    correct_answer: str = Field(
        ..., description="Key letter of the correct option, e.g. 'a'"
    )
    type: Literal["text_multichoice"] = "text_multichoice"
    explanation: Optional[str] = Field(
        None, description="Short factual context for the answer"
    )
    # 2026-07-27 live-run F-e — the structured contract must carry the model's
    # per-question assessment (topic was missing entirely, so every MCQ row
    # landed as topic="General"; category/difficulty had no filling
    # instruction, so the code fallback stamped "general"/"medium" pack-wide).
    topic: Optional[str] = Field(
        None, description="Subject of the question, e.g. 'Geography' or 'Music'"
    )
    category: Optional[str] = Field(
        None,
        description=(
            "Player-facing category filter id. When the prompt names an order "
            "category, copy it exactly; otherwise classify this question as "
            "exactly one of: " + " | ".join(CATEGORIES) + " (see DIFFICULTY & "
            "CATEGORY in the prompt)"
        ),
    )
    difficulty: Optional[str] = Field(
        None,
        description=(
            "easy | medium | hard — honest per-question assessment for a "
            "non-native-English adult player, never one value copied across "
            "the batch"
        ),
    )
    language_dependent: bool = Field(
        False,
        description=(
            "True if the fact holds only as an English lexical convention and "
            "breaks under literal translation: wordplay, spelling, letter "
            "counts, acronyms, and also collective nouns ('a murder of "
            "crows'), idioms, proverbs, English-only naming quirks (#128)"
        ),
    )
    age_appropriate: Optional[str] = Field(
        None,
        description=(
            "Minimum recommended age band: 'all' | '8+' | '12+' | '16+'"
        ),
    )
    pattern_used: Optional[str] = Field(
        None,
        description="snake_case reasoning-pattern key, e.g. 'true_false' or 'odd_one_out'",
    )
    # 2026-07-30 generation review A4 — craft guard "name the wrong assumption"
    # was unenforceable on the structured MCQ path because the schema had no
    # field to carry it. Also feeds the critique judge context.
    why_interesting: Optional[str] = Field(
        None,
        description=(
            "The wrong assumption the player starts from and how the answer "
            "overturns it. If none exists, the question is plain recall — "
            "pick a different fact or framing instead of emitting it"
        ),
    )
    # 2026-07-27 live-run F-d: the structured MCQ contract had no source
    # fields at all, so every MCQ question depended on the token-overlap
    # matcher for attribution — the airport-runway/Library-of-Alexandria
    # misattribution. Letting the model copy the exact fact URL makes the
    # attribution exact at the source; the matcher stays as the gap net.
    source_url: Optional[str] = Field(
        None,
        description=(
            "Exact URL of the ONE source fact this question was built from, "
            "copied verbatim from that fact's Source line"
        ),
    )
    source_excerpt: Optional[str] = Field(
        None,
        description="Short snippet from that same source fact confirming the answer",
    )


class MCQBatchOutput(BaseModel):
    """Structured-output container for one MCQ sub-batch (#42 task 42.25)."""

    questions: List[MCQQuestionItem] = Field(default_factory=list)


class AdvancedQuestionGenerator:
    """Multi-stage question generator with quality optimization."""

    def __init__(
        self,
        generation_model: str = llm_factory.GEN,
        critique_model: str = llm_factory.CRITIQUE,
        generation_temperature: float = 0.8,
        critique_temperature: float = 0.3,
        prompt_version: str = "v2_cot",
        verbose: bool = False,
        fact_first_template: str | None = None,
    ):
        """Initialize advanced question generator.

        Args:
            generation_model: Model for question generation (default: the
                factory GEN role — frontier per 2026-07-30 founder policy)
            critique_model: Model for quality critique (default: factory
                CRITIQUE role)
            generation_temperature: Temperature for generation (0.8 for creativity)
            critique_temperature: Temperature for critique (0.3 for consistency)
            prompt_version: Prompt template version (v2_cot uses Chain of Thought)
            verbose: Enable verbose logging of raw responses and parsed fields
            fact_first_template: Filename (within ``prompts/``) overriding the
                default v3 fact-first template — the #153 Phase A prompt A/B
                lever. ``None`` keeps ``question_generation_v3_fact_first.md``.
        """
        self.verbose = verbose
        # #166: explicit output cap. Under the OpenRouter gateway an unset
        # max_tokens reserves the model's FULL output cap (64k for Fable 5)
        # against remaining credit per request → 402 on a low balance even
        # though a batch needs a fraction of that (D21b gotcha, issue-166).
        # 32768 matches the Bedrock path's default in the factory.
        self.generation_llm = llm_factory.chat_openai(
            generation_model,
            temperature=generation_temperature,
            max_tokens=32768,
        )
        self.critique_llm = llm_factory.chat_openai(
            critique_model,
            temperature=critique_temperature,
        )

        self.generation_model = generation_model
        self.critique_model = critique_model
        self.prompt_version = prompt_version

        # Load appropriate prompt template
        current_dir = os.path.dirname(__file__)
        if prompt_version == "direct_v1":
            # #166 D21b — the canonical prod prompt for the no-facts path
            # (founder 2026-08-24: Fable 5 + direct v1, 8.01 @ n=70).
            template_path = os.path.join(
                current_dir, "..", "..", "prompts", "question_generation_direct.md"
            )
        elif prompt_version == "v2_cot":
            template_path = os.path.join(
                current_dir, "..", "..", "prompts", "question_generation_v2_cot.md"
            )
        else:
            template_path = os.path.join(
                current_dir, "..", "..", "prompts", "question_generation.md"
            )

        self.prompt_builder = PromptBuilder(template_path=template_path)
        # #236 — kids variant of the direct prompt, picked per order in
        # `_build_batch_prompt` for a child-band audience.
        self.kids_prompt_builder = PromptBuilder(
            template_path=os.path.join(
                current_dir, "..", "..", "prompts", "question_generation_direct_kids.md"
            )
        )

        # Load V3 fact-first template (used when source_facts provided).
        # #153 Phase A: an explicit override must exist — a typo'd experiment
        # arm silently falling back to the default template would poison the
        # whole A/B comparison, so that path fails loud instead.
        v3_template_path = os.path.join(
            current_dir,
            "..",
            "..",
            "prompts",
            fact_first_template or "question_generation_v3_fact_first.md",
        )
        self.v3_prompt_builder = None
        if os.path.exists(v3_template_path):
            self.v3_prompt_builder = PromptBuilder(template_path=v3_template_path)
        elif fact_first_template is not None:
            raise FileNotFoundError(
                f"fact_first_template override not found: {v3_template_path}"
            )

        # Issue #46 task 46.B4b — open/logical branch template. Open-shape
        # questions (mechanism + lateral puzzles) are generated through this
        # prompt so they emit the two-field `headline_answer` + `explanation`
        # contract (46.B3); pure puzzles are tagged `pipeline="logical_puzzle"`.
        open_template_path = os.path.join(
            current_dir, "..", "..", "prompts", "question_generation_open.md"
        )
        self.open_prompt_builder = None
        if os.path.exists(open_template_path):
            self.open_prompt_builder = PromptBuilder(template_path=open_template_path)

        # Issue #76 F-3a — load the per-category fact-first prompts named in
        # _CATEGORY_PROMPT_FILES, each behind the same os.path.exists guard as the
        # v3/open builders above. `_build_batch_prompt` dispatches to the matching
        # builder for an order whose category is registered here; an unregistered
        # category (or a missing prompt file) falls through to the generic v3 path.
        self.category_prompt_builders: dict[str, PromptBuilder] = {}
        for category, filename in _CATEGORY_PROMPT_FILES.items():
            category_template_path = os.path.join(
                current_dir, "..", "..", "prompts", filename
            )
            if os.path.exists(category_template_path):
                self.category_prompt_builders[category] = PromptBuilder(
                    template_path=category_template_path
                )

        # A2 (2026-07-30): fail loud at load when a fact-first template lacks
        # an injection placeholder — see _REQUIRED_FACT_FIRST_PLACEHOLDERS.
        fact_first_builders = {"v3_fact_first": self.v3_prompt_builder}
        fact_first_builders.update(self.category_prompt_builders)
        for label, builder in fact_first_builders.items():
            if builder is None:
                continue
            missing = [
                p
                for p in _REQUIRED_FACT_FIRST_PLACEHOLDERS
                if p not in builder.template
            ]
            if missing:
                raise ValueError(
                    f"Fact-first template {label!r} ({builder.template_path}) is "
                    f"missing injection placeholder(s) {missing} — quality "
                    "machinery would silently not fire (generation review A2)."
                )

        # Load critique prompt (prefer V2 calibrated version)
        critique_v2_path = os.path.join(
            current_dir, "..", "..", "prompts", "question_critique_v2.md"
        )
        critique_v1_path = os.path.join(
            current_dir, "..", "..", "prompts", "question_critique.md"
        )
        critique_template_path = critique_v2_path if os.path.exists(critique_v2_path) else critique_v1_path
        with open(critique_template_path, "r", encoding="utf-8") as f:
            self.critique_template = f.read()

    async def generate_questions(
        self,
        count: int = 10,
        difficulty: Optional[str] = None,
        topics: Optional[List[str]] = None,
        categories: Optional[List[str]] = None,
        question_type: str = "text",
        excluded_topics: Optional[List[str]] = None,
        avoid_questions: Optional[List[str]] = None,
        user_bad_examples: Optional[List[str]] = None,
        enable_best_of_n: bool = True,
        n_multiplier: Optional[int] = None,
        min_quality_score: float = 7.0,
        source_facts: Optional[list] = None,
        mcq_patterns: Optional[set[str]] = None,
        mcq_emphasis: bool = False,
        open_count: int = 0,
        order_brief: str = "",
        audience: Optional[str] = None,
    ) -> List[Question]:
        """Generate questions using multi-stage quality pipeline.

        Pipeline:
        1. Generate N x count questions (Best-of-N)
        2. Critique each question with LLM judge
        3. Select top-scoring questions
        4. Optionally regenerate low-scoring questions

        Args:
            count: Number of questions to return
            difficulty: easy, medium, or hard; None (default) = mixed batch —
                the prompt asks the LLM to assess each question and aim for a
                spread (2026-07-27 live-run F-e)
            topics: Preferred topics
            categories: Question categories
            question_type: text or text_multichoice
            excluded_topics: Topics to avoid
            avoid_questions: Previously asked questions to avoid
            user_bad_examples: Questions users rated poorly
            enable_best_of_n: Use Best-of-N selection (default: True)
            n_multiplier: Generate this many times count. ``None`` (default)
                resolves to ``feature_flags.overgen_multiplier()`` — 2× since
                2026-08-03 (#135 D6 call-count diet, was 3×;
                ``OVERGEN_MULTIPLIER`` env restores the old breadth)
            min_quality_score: Minimum acceptable score (default: 7.0/10)
            source_facts: Optional list of Fact objects for fact-first generation.
                When provided, uses V3 fact-first prompt template instead of V2.
            mcq_patterns: Optional set of reasoning-pattern keys (e.g.
                ``{"true_false", "odd_one_out"}``) for which the LLM must emit
                ``possible_answers`` + a key-letter ``correct_answer``. Routes
                via the ``{mcq_patterns_section}`` prompt placeholder; the
                per-question ``Question.type`` is set later by
                ``GenerationStage`` (#42 task 42.9a) based on the pattern the
                LLM ended up choosing.
            mcq_emphasis: When True (an MCQ-biased order, #42 task 42.20),
                the ``{mcq_patterns_section}`` carries a hard quota — at
                least 7 of every 10 questions must use an MCQ pattern — and
                exempts those patterns from the diversity rule's cap. The
                order prompt never reaches the generation LLM, so this bool
                is the only channel for the emphasis.
            order_brief: #192 — rendered ``order_brief_section`` (the
                player's request + output language) appended to every
                generation prompt of this call. Empty = no tail.
            audience: #236 — the order's audience; a child band writes the
                generic-path batches with the kids prompt. None = adults.

        Returns:
            List of Question objects with quality metadata

        Example:
            >>> generator = AdvancedQuestionGenerator()
            >>> questions = await generator.generate_questions(
            ...     count=10,
            ...     difficulty="medium",
            ...     topics=["science"],
            ...     enable_best_of_n=True,
            ...     n_multiplier=3  # Generate 30, return best 10
            ... )
        """
        token = _ORDER_BRIEF.set(order_brief)
        audience_token = _ORDER_AUDIENCE.set(audience)
        try:
            return await self._generate_questions(
                count=count,
                difficulty=difficulty,
                topics=topics,
                categories=categories,
                question_type=question_type,
                excluded_topics=excluded_topics,
                avoid_questions=avoid_questions,
                user_bad_examples=user_bad_examples,
                enable_best_of_n=enable_best_of_n,
                n_multiplier=n_multiplier,
                source_facts=source_facts,
                mcq_patterns=mcq_patterns,
                mcq_emphasis=mcq_emphasis,
                open_count=open_count,
            )
        finally:
            _ORDER_AUDIENCE.reset(audience_token)
            _ORDER_BRIEF.reset(token)

    async def _generate_questions(
        self,
        *,
        count: int,
        difficulty: Optional[str],
        topics: Optional[List[str]],
        categories: Optional[List[str]],
        question_type: str,
        excluded_topics: Optional[List[str]],
        avoid_questions: Optional[List[str]],
        user_bad_examples: Optional[List[str]],
        enable_best_of_n: bool,
        n_multiplier: Optional[int],
        source_facts: Optional[list],
        mcq_patterns: Optional[set[str]],
        mcq_emphasis: bool,
        open_count: int,
    ) -> List[Question]:
        # Issue #46 task 46.B4b — generate the open-shape slice through the
        # dedicated open/logical prompt (two-field `headline_answer` +
        # `explanation` contract, 46.B3). Best-of-N / critique stays on the
        # closed slice; the open slice is generated directly so the sentence
        # answer survives the critique judge unchanged.
        # 2026-08 (founder call) — per-call example rotation replaces the old
        # once-per-order `example_pack` sample. Every LLM call this order fans
        # out into (open slice, best-of-N batch, each MCQ sub-batch) now
        # resamples gold/anti-pattern examples independently via the prompt
        # builder's own default (`excellent_examples`/`anti_examples` left
        # unset below). The static prompt prefix stays cacheable regardless —
        # see CACHE_BREAKPOINT_MARKER, which now sits ABOVE the example
        # sections in the fact-first templates.
        open_questions: List[Question] = []
        if open_count > 0:
            print(f"Generating {open_count} open-shape questions...")
            open_questions = await self._generate_batch(
                count=open_count,
                difficulty=difficulty,
                topics=topics,
                categories=categories,
                question_type=question_type,
                excluded_topics=excluded_topics,
                avoid_questions=avoid_questions,
                user_bad_examples=user_bad_examples,
                open_shape=True,
            )
            count = max(0, count - open_count)
        if count == 0:
            return open_questions

        # Issue #42 task 42.20 (Risk #7 escalation) — MCQ-emphasis orders
        # generate one small sub-batch per MCQ pattern instead of a single
        # large best-of-N call. Asking the generation LLM for
        # ``count * n_multiplier`` (~57) questions at once returned only 4–10
        # raw questions live (collapsing yield), and a single mixed-pattern
        # call let the model satisfy the quota with whichever MCQ pattern was
        # easiest — or none. Pinning each small sub-batch to one pattern keeps
        # per-call counts small (the LLM actually fills them) and forces
        # coverage across every key in ``PATTERNS_TO_MCQ``.
        if mcq_emphasis and mcq_patterns:
            closed_questions = await self._generate_mcq_sub_batches(
                count=count,
                difficulty=difficulty,
                topics=topics,
                categories=categories,
                question_type=question_type,
                excluded_topics=excluded_topics,
                avoid_questions=avoid_questions,
                user_bad_examples=user_bad_examples,
                source_facts=source_facts,
                mcq_patterns=mcq_patterns,
            )
            return open_questions + closed_questions

        if enable_best_of_n:
            # Stage 1: Generate N x count questions
            if n_multiplier is None:
                n_multiplier = feature_flags.overgen_multiplier()
            generate_count = count * n_multiplier
            print(f"Stage 1: Generating {generate_count} questions...")

            raw_questions = await self._generate_batch(
                count=generate_count,
                difficulty=difficulty,
                topics=topics,
                categories=categories,
                question_type=question_type,
                excluded_topics=excluded_topics,
                avoid_questions=avoid_questions,
                user_bad_examples=user_bad_examples,
                source_facts=source_facts,
                mcq_patterns=mcq_patterns,
                mcq_emphasis=mcq_emphasis,
            )

            print(f"Generated {len(raw_questions)} raw questions")

            # #163 (gen-review D14): deterministic per-question craft gates run
            # BEFORE the critic — a candidate a pure function will reject in
            # ScoringStage anyway must not spend a paid critique call or win a
            # pairwise-selection slot from a viable sibling. Batch-level gates
            # (T/F imbalance, composition key balance) and the downstream
            # enforcement itself stay where they are — defence in depth; this
            # is a spend/slot optimisation, not a replacement.
            if feature_flags.craft_guards_enforce():
                raw_questions, prefiltered = self._prefilter_craft_gates(
                    raw_questions
                )
                if prefiltered:
                    print(
                        f"Deterministic craft gates pre-filtered {prefiltered} "
                        f"raw candidate(s) before critique (#163)"
                    )

            # Stage 2: Critique each question (concurrently — the critique
            # model is a frontier judge since 2026-07-30; serial calls made
            # this stage the wall-clock bottleneck).
            print(f"Stage 2: Critiquing {len(raw_questions)} questions...")
            critique_sem = asyncio.Semaphore(8)

            async def _critique_bounded(q: Question):
                async with critique_sem:
                    return await self._critique_question(q)

            critiques = await asyncio.gather(
                *(_critique_bounded(q) for q in raw_questions)
            )

            questions_with_scores = []
            for q, critique in zip(raw_questions, critiques):
                if critique is None:
                    # A6 (2026-07-30): a failed judge is a loud unknown, never
                    # a fabricated "acceptable 5.0". Unscored candidates rank
                    # behind every scored one; the error is kept on provenance.
                    critique = {
                        "overall_score": None,
                        "verdict": "unscored",
                        "critique_model": self.critique_model,
                        "error": "critique_failed_after_retry",
                    }
                provenance = q.generation_metadata or GenerationProvenance()
                merged_extra = dict(provenance.extra)
                merged_extra.update(critique)
                q.generation_metadata = provenance.model_copy(update={
                    "critique_model": self.critique_model,
                    "critique_score": critique.get("overall_score"),
                    "extra": merged_extra,
                })
                questions_with_scores.append((q, critique.get("overall_score")))

            # Stage 3: absolute-score prefilter, then pairwise refinement
            # (2026-07-30 review, section C: judges rank pairs far better
            # than they place absolute scores).
            print("Stage 3: Selecting best questions (pairwise refinement)...")
            selected_questions = await self._select_top_pairwise(
                questions_with_scores, count
            )

            # #42 task 42.29 — the dead Stage 4 "regenerate low-quality" stub
            # (it warned but never acted — false confidence) was removed. The
            # real ship gate is now ScoringStage's fail-loud minimum-score drop.
            # `min_quality_score` stays on the signature: it is still accepted
            # via the order API (app/api/routes.py → generate_questions); it is
            # simply no longer consumed in this best-of-N selection path.
            return open_questions + selected_questions

        else:
            # Simple generation without Best-of-N
            closed_questions = await self._generate_batch(
                count=count,
                difficulty=difficulty,
                topics=topics,
                categories=categories,
                question_type=question_type,
                excluded_topics=excluded_topics,
                avoid_questions=avoid_questions,
                user_bad_examples=user_bad_examples,
                source_facts=source_facts,
                mcq_patterns=mcq_patterns,
                mcq_emphasis=mcq_emphasis,
            )
            return open_questions + closed_questions

    async def _generate_mcq_sub_batches(
        self,
        count: int,
        difficulty: Optional[str],
        topics: Optional[List[str]],
        categories: Optional[List[str]],
        excluded_topics: Optional[List[str]],
        avoid_questions: Optional[List[str]],
        user_bad_examples: Optional[List[str]],
        source_facts: Optional[list],
        mcq_patterns: set[str],
        question_type: str = "text",
    ) -> List[Question]:
        """Generate ``count`` questions as one small sub-batch per MCQ pattern.

        Issue #42 task 42.20 (Risk #7). MCQ-emphasis orders previously routed
        through the best-of-N path, which asked the LLM for
        ``count * n_multiplier`` (~57) questions in a single call — live runs
        returned only 4–10 raw questions, and a single mixed-pattern call let
        the model satisfy the quota with whichever MCQ pattern was easiest (or
        skip MCQ entirely). Splitting ``count`` into one sub-batch per pattern
        keeps each call small enough that the LLM actually fills it, and forces
        coverage across every key in ``mcq_patterns``. Each sub-batch lists a
        single pattern with ``mcq_emphasis=True`` so the activation section
        pins that pattern's shape as the required output. Best-of-N
        *over-generation* is intentionally skipped here — the downstream
        ``ScoringStage`` is the quality gate, and over-generating to ~57 is the
        very failure mode this path replaces. The self_critique judge still
        runs as opt-in **telemetry** (#72 P4.2, dormant behind
        ``MCQ_CRITIQUE_TELEMETRY``): it annotates each kept question with a
        ``critique_score`` but drops nothing.
        """
        patterns = sorted(mcq_patterns)
        # Spread `count` across the patterns as evenly as possible; the first
        # `extra` patterns absorb the remainder so the totals sum to `count`.
        base, extra = divmod(count, len(patterns))
        per_pattern = [base + (1 if i < extra else 0) for i in range(len(patterns))]
        print(
            f"MCQ emphasis: {count} questions across {len(patterns)} "
            f"per-pattern sub-batches {dict(zip(patterns, per_pattern))}"
        )

        # #42 task 42.28 — give each per-pattern sub-batch a DISJOINT slice of
        # the source facts. Passing the identical ``source_facts`` to every
        # sub-batch made the patterns mine the same handful of facts and emit
        # near-duplicate questions (e.g. four variants of "Bob Dylan's Nobel").
        # Contiguous partitioning keeps the slices distinct so each pattern
        # draws on different material.
        fact_slices = self._partition_facts(source_facts, len(patterns))

        async def _one(pattern: str, n: int, facts: Optional[list]) -> List[Question]:
            if n <= 0:
                return []
            # #42 task 42.25 — each sub-batch now goes through structured
            # output so the LLM cannot silently emit free-form ``text`` for
            # an MCQ-pinned pattern (the 2/13-yield failure). The classic
            # ``_generate_batch`` path stays for non-MCQ generation.
            try:
                return await self._generate_mcq_batch_structured(
                    count=n,
                    difficulty=difficulty,
                    topics=topics,
                    categories=categories,
                    question_type=question_type,
                    excluded_topics=excluded_topics,
                    avoid_questions=avoid_questions,
                    user_bad_examples=user_bad_examples,
                    source_facts=facts,
                    mcq_patterns={pattern},
                )
            except Exception as exc:  # noqa: BLE001
                # #72 P1.3 (= #42 task 42.31) — crash isolation. One pattern's
                # sub-batch failing (LLM timeout, malformed structured output)
                # must not sink the other patterns. Drop just this sub-batch
                # and let the siblings through.
                print(f"MCQ sub-batch for pattern {pattern!r} failed: {exc!r}")
                return []

        # `return_exceptions=True` is a belt-and-suspenders net for the
        # per-sub-batch try/except above (#72 P1.3): if a failure ever slips
        # past ``_one`` it surfaces here as a value instead of cancelling the
        # surviving sub-batches, and the ``isinstance`` guard then skips it.
        batches = await asyncio.gather(
            *(
                _one(p, n, facts)
                for p, n, facts in zip(patterns, per_pattern, fact_slices)
            ),
            return_exceptions=True,
        )
        questions: List[Question] = [
            q for batch in batches if isinstance(batch, list) for q in batch
        ]
        print(f"MCQ sub-batches produced {len(questions)} raw questions")

        # #72 P4.2 (RC-7) — restore self_critique telemetry on the MCQ path.
        # The sub-batch architecture deliberately does NOT over-generate
        # (best-of-N *selection* asking for ~57 in one call is the yield
        # collapse this path replaced — see the issue's "Do NOT retry"). The
        # critique judge can still run as pure telemetry: when the dormant
        # ``MCQ_CRITIQUE_TELEMETRY`` flag is on it annotates each kept
        # question's provenance with a ``critique_score`` so MCQ quality is
        # observable (fun was measured in ~5 places for text, 0 for MCQ). No
        # question is dropped — ``ScoringStage`` stays the ship gate.
        if feature_flags.mcq_critique_telemetry():
            for q in questions:
                critique = await self._critique_question(q)
                if critique is None:
                    # A6: telemetry must not fabricate a score; record the miss.
                    critique = {
                        "verdict": "unscored",
                        "critique_model": self.critique_model,
                        "error": "critique_failed_after_retry",
                    }
                provenance = q.generation_metadata or GenerationProvenance()
                merged_extra = dict(provenance.extra)
                merged_extra.update(critique)
                q.generation_metadata = provenance.model_copy(update={
                    "critique_model": self.critique_model,
                    "critique_score": critique.get("overall_score"),
                    "extra": merged_extra,
                })

        return questions

    @staticmethod
    def _partition_facts(facts: Optional[list], n: int) -> List[Optional[list]]:
        """Split ``facts`` into ``n`` disjoint contiguous chunks (#42 task 42.28).

        One chunk per MCQ pattern sub-batch. The chunks are disjoint and
        cover the input in order, so no two sub-batches see the same fact —
        the fix for the near-duplicate questions that resulted from handing
        every sub-batch the identical fact list. Sizes follow the same
        even-split-with-remainder rule as ``per_pattern`` above. When there
        are no facts (or fewer facts than patterns) the spare slots get
        ``None`` so those sub-batches fall back to the fact-free prompt, the
        pre-42.28 behaviour.
        """
        if n <= 0:
            return []
        if not facts:
            return [None] * n
        base, extra = divmod(len(facts), n)
        slices: List[Optional[list]] = []
        start = 0
        for i in range(n):
            size = base + (1 if i < extra else 0)
            chunk = facts[start:start + size]
            slices.append(chunk or None)
            start += size
        return slices

    @staticmethod
    def _best_matching_fact(question: Question, facts: list):
        """The fact whose text best overlaps this question, or ``None`` when
        nothing shares a content word.

        Matches the model's confirming ``source_excerpt`` (classic/text path)
        and the question/answer/explanation (MCQ structured path, which carries
        no excerpt at all) against each fact's ``text`` + ``excerpt``. Lets a
        question be linked to the fact it was actually built from instead of the
        pack's first sourced fact (issue #72 single-URL misattribution).
        """
        q_tokens = _content_tokens(
            question.source_excerpt,
            question.question,
            question.correct_answer,
            question.explanation,
        )
        if not q_tokens:
            return None
        best = None
        # #153 round-2: a single shared content word is a coincidence, not an
        # attribution (seed-153 q29: an invented riddle mentioning "water"
        # matched the Mariana Trench fact and shipped with its citation).
        # Require ≥2 shared tokens; weaker overlaps fall through to the
        # marked fallback, which the orchestrator now drops/clears.
        best_score = 1
        for fact in facts:
            f_tokens = _content_tokens(
                getattr(fact, "text", None), getattr(fact, "excerpt", None)
            )
            score = len(q_tokens & f_tokens)
            if score > best_score:
                best_score = score
                best = fact
        return best

    @staticmethod
    def _prefilter_craft_gates(
        questions: List[Question],
    ) -> tuple[List[Question], int]:
        """#163 (gen-review D14): per-question deterministic craft gates.

        Runs the pure per-question guards (stem leak, over-long answer,
        imperial units) on raw candidates before the critique stage. Only
        per-question gates belong here — batch-level ones (T/F key imbalance)
        need the final batch and stay in ScoringStage/Composition, and
        ``undated_record_reason`` is shadow-only by contract. The same guards
        still enforce downstream, so a candidate slipping past here changes
        cost, never delivery.
        """
        from ..scoring import craft_guards

        viable: List[Question] = []
        filtered = 0
        for q in questions:
            reason = craft_guards.stem_leak_reason(
                q.question, q.correct_answer, q.possible_answers
            )
            if reason is None:
                reason = craft_guards.long_answer_reason(
                    q.correct_answer, q.possible_answers
                )
            if reason is None:
                reason = craft_guards.units_reason(
                    q.question, q.correct_answer, q.possible_answers,
                    language=q.language,
                )
            # #261: only stems written under the plain-stem rule (kids keep
            # their own shape).
            if (
                reason is None
                and feature_flags.gen_plain_stem()
                and q.generation_metadata is not None
                and "plain_stem" in q.generation_metadata.extra
            ):
                reason = craft_guards.plain_stem_reason(q.question)
            if reason is not None:
                filtered += 1
                logger.warning(
                    "Pre-critique craft gate dropped candidate id=%s "
                    "reason=%s (#163)",
                    q.id,
                    reason,
                )
                continue
            viable.append(q)
        return viable, filtered

    def _enforce_citation_integrity(
        self, questions: List[Question], facts: Optional[list]
    ) -> int:
        """#161 (gen-review D13): a fabricated citation is an absolute ban.

        The generation model writes ``source_url``/``source_excerpt`` fields
        itself and nothing validated them — a citation is only kept when it
        matches a fact this batch was actually given. In direct mode (no
        facts) every model-emitted citation is fabricated by definition and
        is stripped; in grounded mode a non-matching URL is stripped and the
        slot handed back to ``_attribute_sources`` (a genuine match refills
        it, otherwise the fallback mark → F8 drops the question fail-closed).
        Returns the strip count.
        """
        allowed = {getattr(f, "source_url", None) for f in (facts or [])}
        allowed.discard(None)
        stripped = 0
        for q in questions:
            if q.source_url and q.source_url not in allowed:
                logger.warning(
                    "Stripped fabricated citation on question id=%s url=%r "
                    "(not among the %d sourced fact URLs — #161/D13)",
                    q.id,
                    q.source_url,
                    len(allowed),
                )
                q.source_url = None
                q.source_excerpt = None
                self._mark_source_attribution(q, "fabricated_citation_stripped")
                stripped += 1
        return stripped

    def _attribute_sources(
        self, questions: List[Question], facts: Optional[list]
    ) -> None:
        """Stamp each question with the ``source_url``/``source_excerpt`` of the
        fact it was built from, scoped to the facts this sub-batch actually saw
        (its disjoint ``_partition_facts`` slice).

        Replaces the orchestrator's single global fallback fact that made an
        entire pack cite one URL (issue #72). Only fills gaps — a ``source_url``
        the model itself emitted is kept. A question that matches nothing falls
        back to the slice's first sourced fact (still slice-local, never the
        global pack head); the orchestrator's global net + the F8 gate catch
        anything still unsourced (e.g. a fact-free sub-batch).

        2026-07-27 live-run F-d: a fallback-stamped URL is by construction a
        sibling fact's URL, which is worse than null for a fact-check pass —
        so the fallback now marks provenance ``source_attribution:
        "unmatched_fallback"`` instead of passing as a real attribution.
        """
        if not facts:
            return
        sourced = [f for f in facts if getattr(f, "source_url", None)]
        if not sourced:
            return
        for q in questions:
            if q.source_url:
                continue
            match = self._best_matching_fact(q, sourced)
            if match is None:
                match = sourced[0]
                self._mark_source_attribution(q, "unmatched_fallback")
            q.source_url = getattr(match, "source_url", None)
            if q.source_excerpt is None:
                q.source_excerpt = getattr(match, "excerpt", None) or getattr(
                    match, "text", None
                )

    @staticmethod
    def _mark_source_attribution(question: Question, value: str) -> None:
        """Record on provenance that ``source_url`` is not a real attribution."""
        provenance = question.generation_metadata or GenerationProvenance()
        extra = dict(provenance.extra)
        extra["source_attribution"] = value
        question.generation_metadata = provenance.model_copy(
            update={"extra": extra}
        )

    @staticmethod
    async def _ainvoke_generation(llm, messages):
        """Invoke a generation LLM with one bounded retry on a non-JSON body
        or a blocked output.

        #142: OpenRouter can return a 200 response whose body is not JSON
        (proxy/Cloudflare error page or truncated body on very long calls);
        the SDK raises ``json.JSONDecodeError`` instead of retrying, killing
        the whole batch. Log the raw body (``e.doc``) to confirm the theory
        on next occurrence, then re-invoke exactly once; a second failure
        propagates as before (stage belt still caps the stage).

        Blocked output (fresh-topup 2026-12-23): the provider's filter judges
        the sampled text, so a second sample of the same prompt can pass.
        """
        try:
            return await llm.ainvoke(messages)
        except json.JSONDecodeError as e:
            body = e.doc or ""
            around = body[max(0, e.pos - 100):e.pos + 100]
            print(
                f"#142 non-JSON provider response "
                f"(len={len(body)}, pos={e.pos}): retrying once. "
                f"Body head: {body[:300]!r} … around error: {around!r}"
            )
            return await llm.ainvoke(messages)
        except Exception as e:
            if not is_output_blocked(e):
                raise
            logger.warning("provider blocked the generated output, retrying once: %s", e)
            return await llm.ainvoke(messages)

    async def _generate_batch(
        self,
        count: int,
        difficulty: Optional[str],
        topics: Optional[List[str]],
        categories: Optional[List[str]],
        question_type: str,
        excluded_topics: Optional[List[str]],
        avoid_questions: Optional[List[str]],
        user_bad_examples: Optional[List[str]],
        source_facts: Optional[list] = None,
        mcq_patterns: Optional[set[str]] = None,
        mcq_emphasis: bool = False,
        open_shape: bool = False,
    ) -> List[Question]:
        """Generate a batch of questions.

        Args:
            source_facts: Optional list of Fact objects. When provided,
                uses V3 fact-first prompt template with facts injected.
            mcq_patterns: Reasoning-pattern keys that must emit MCQ payloads.
                Rendered into ``{mcq_patterns_section}`` of the prompt; the
                LLM is told to set ``reasoning.pattern_used`` to one of the
                snake_case keys and emit ``possible_answers`` + key-letter
                ``correct_answer`` when it picks one.

        Gold/anti-pattern examples are sampled fresh for THIS call (founder
        call, 2026-08: per-call rotation over within-order prompt-cache
        stability) — ``_build_batch_prompt`` leaves ``excellent_examples``/
        ``anti_examples`` unset so the prompt builder's own default sampling
        fires every time.
        """
        prompt, prompt_version, use_open, use_fact_first = self._build_batch_prompt(
            count=count,
            difficulty=difficulty,
            topics=topics,
            categories=categories,
            question_type=question_type,
            excluded_topics=excluded_topics,
            avoid_questions=avoid_questions,
            user_bad_examples=user_bad_examples,
            source_facts=source_facts,
            mcq_patterns=mcq_patterns,
            mcq_emphasis=mcq_emphasis,
            open_shape=open_shape,
        )

        # Call LLM
        response = await self._ainvoke_generation(self.generation_llm, [
            HumanMessage(content=self._prompt_message_content(prompt))
        ])

        # Parse response
        questions = self._parse_response(
            llm_factory.message_text(response),
            default_difficulty=difficulty or "medium",
            default_category=categories[0] if categories else ""
        )

        return self._finalize_questions(
            questions,
            prompt_version=prompt_version,
            use_open=use_open,
            use_fact_first=use_fact_first,
            source_facts=source_facts,
        )

    def _build_batch_prompt(
        self,
        *,
        count: int,
        difficulty: Optional[str],
        topics: Optional[List[str]],
        categories: Optional[List[str]],
        question_type: str,
        excluded_topics: Optional[List[str]],
        avoid_questions: Optional[List[str]],
        user_bad_examples: Optional[List[str]],
        source_facts: Optional[list] = None,
        mcq_patterns: Optional[set[str]] = None,
        mcq_emphasis: bool = False,
        open_shape: bool = False,
        response_format_section: Optional[str] = None,
    ):
        """Select the prompt template and render the generation prompt.

        Extracted from ``_generate_batch`` (#42 task 42.25) so the
        structured-output MCQ path reuses the identical template-selection
        and section-rendering rules instead of duplicating them. Returns
        ``(prompt, prompt_version, use_open, use_fact_first)``.

        ``response_format_section`` overrides the builder's prose-JSON output
        contract; the structured MCQ path passes the tool-schema note so the
        prompt never ships two conflicting output contracts (review A4).

        Gold/anti-pattern examples are NOT pinned here (founder call,
        2026-08): ``excellent_examples``/``anti_examples`` are left unset so
        ``prompt_builder.build_prompt`` samples a fresh pair every call —
        per-call rotation over within-order prompt-cache stability.
        """
        # Determine which prompt builder and version to use. The open/logical
        # branch (46.B4b) takes precedence and never uses source_facts — open
        # questions are generated from the dedicated prompt, not fact-first.
        use_open = open_shape and self.open_prompt_builder is not None
        use_fact_first = (
            not use_open and source_facts and self.v3_prompt_builder is not None
        )
        if use_open:
            prompt_builder = self.open_prompt_builder
            prompt_version = "open"
        elif use_fact_first:
            # Issue #76 F-3a — category→builder dispatch. When the order's
            # category is registered in `category_prompt_builders`, select that
            # category's fact-first prompt (e.g. entertainment tone + driving
            # safety); an unregistered category is byte-identical to the generic
            # v3 path. Kept *inside* this `use_fact_first` branch so the
            # {facts_section}/{escape_hatch_section}/{mcq_patterns_section}
            # injection below still runs unchanged (C-b) — the dispatch changes
            # *which* fact-first builder, never *whether* facts are injected.
            category = categories[0] if categories else None
            if category in self.category_prompt_builders:
                prompt_builder = self.category_prompt_builders[category]
                prompt_version = f"v3_fact_first_{category}"
            else:
                prompt_builder = self.v3_prompt_builder
                prompt_version = "v3_fact_first"
        else:
            prompt_builder = self.prompt_builder
            prompt_version = self.prompt_version

        # Build the facts section for V3 prompt
        extra_kwargs = {}
        # #236 — a child-band order writes its generic-path batches with the
        # kids prompt, band and difficulty as two separate axes. Open and
        # fact-first never run for one (GenerationStage / PackGenerator).
        band = _ORDER_AUDIENCE.get()
        if not use_open and not use_fact_first and order_audience.is_child(band):
            prompt_builder = self.kids_prompt_builder
            prompt_version = KIDS_PROMPT_VERSION
            extra_kwargs["band_section"] = order_audience.band_section(band)
            extra_kwargs["difficulty_player"] = order_audience.difficulty_player(band)
        if use_fact_first:
            facts_section = self._format_facts_section(source_facts)
            extra_kwargs["facts_section"] = facts_section
            # Issue #72 P2.2 (Lever B) — inject the v3 escape hatch only when
            # the flag is on. Dormant by default: with the flag off the
            # placeholder falls back to its empty default so the prompt is
            # byte-identical to today's hard-bound v3.
            if feature_flags.v3_escape_hatch():
                extra_kwargs["escape_hatch_section"] = _V3_ESCAPE_HATCH_SECTION
            # Issue #72 Phase 3 — same dormant-injection mechanism for the
            # founder-calibrated craft guards.
            if feature_flags.gen_craft_guards():
                extra_kwargs["craft_guards_section"] = _V3_CRAFT_GUARDS_SECTION

        # Issue #42 task 42.9b — render MCQ activation rules into the prompt.
        # Empty section when no MCQ patterns are configured so the prompt
        # reads cleanly for non-MCQ runs (and back-compat with callers that
        # haven't been wired through yet, e.g. ad-hoc scripts).
        extra_kwargs["mcq_patterns_section"] = self._format_mcq_patterns_section(
            mcq_patterns, mcq_emphasis=mcq_emphasis
        )

        # A4 (2026-07-30) — the structured MCQ path replaces the prose-JSON
        # output contract with the tool-schema note.
        if response_format_section is not None:
            extra_kwargs["response_format_section"] = response_format_section

        # Build prompt
        prompt = prompt_builder.build_prompt(
            count=count,
            difficulty=difficulty,
            topics=topics,
            categories=categories,
            question_type=question_type,
            excluded_topics=excluded_topics,
            avoid_questions=avoid_questions,
            user_bad_examples=user_bad_examples,
            generation_model=self.generation_model,
            **extra_kwargs,
        ) + _ORDER_BRIEF.get()
        if (
            feature_flags.gen_plain_stem()
            and not use_open
            and prompt_builder is not self.kids_prompt_builder
        ):
            prompt += _PLAIN_STEM_SECTION
        if feature_flags.gen_checked_claims():
            prompt += _CHECKED_CLAIMS_SECTION
        return prompt, prompt_version, use_open, use_fact_first

    def _prompt_message_content(self, prompt: str):
        """Message content for a generation prompt, honouring the cache marker.

        Under the OpenRouter gateway with an Anthropic generation model, the
        static prefix (everything above ``CACHE_BREAKPOINT_MARKER``) is sent
        as a ``cache_control`` text block so repeated calls within one order
        (and sequential top-ups) read it from the provider prompt cache.
        Everywhere else the marker is stripped — static-first ordering still
        benefits providers with implicit prefix caching.
        """
        if CACHE_BREAKPOINT_MARKER not in prompt:
            return prompt
        static, dynamic = prompt.split(CACHE_BREAKPOINT_MARKER, 1)
        if (
            llm_factory.gateway() == llm_factory.OPENROUTER
            and llm_factory.provider_for_model(self.generation_model) == "anthropic"
        ):
            return [
                {
                    "type": "text",
                    "text": static,
                    "cache_control": {"type": "ephemeral"},
                },
                {"type": "text", "text": dynamic},
            ]
        return static + dynamic

    def _finalize_questions(
        self,
        questions: List[Question],
        *,
        prompt_version: str,
        use_open: bool,
        use_fact_first: bool,
        source_facts: Optional[list] = None,
    ) -> List[Question]:
        """Attach provenance metadata, then dedup vs gold standard + check diversity.

        Extracted from ``_generate_batch`` (#42 task 42.25) so the
        structured-output MCQ path tags provenance (pattern lift,
        ``pipeline`` classification) and post-filters identically to the
        classic free-text path.
        """
        # Add generation metadata
        for q in questions:
            # Issue #42 task 42.9b — preserve LLM-emitted `pattern_used` so
            # the post-generation type-tagging step in `GenerationStage`
            # (42.9a) can route the question via `PATTERNS_TO_MCQ`. The
            # `_parse_response` → `Question.from_dict` path lands the
            # parsed `reasoning` dict under `generation_metadata.extra`
            # (via GenerationProvenance._absorb_unknown_keys); we lift
            # `pattern_used` into the typed `reasoning_pattern` slot here.
            pattern_used = self._extract_pattern_used(q.generation_metadata)
            # A4 (2026-07-30): keep the model's why_interesting on provenance —
            # it is the craft-guard "name the wrong assumption" evidence and
            # would otherwise be dropped when provenance is rebuilt below.
            why_interesting = self._extract_reasoning_field(
                q.generation_metadata, "why_interesting"
            )
            # Issue #46 task 46.B4b — tag pure lateral puzzles
            # `pipeline="logical_puzzle"` at generation time so F8's
            # source_url relaxation (46.B4a / D4) applies; open-mechanism
            # questions stay web-verifiable and keep no special pipeline.
            if use_open:
                pipeline = (
                    "logical_puzzle"
                    if verification_mode(pattern_used, q.question) == "logical"
                    else None
                )
            elif use_fact_first:
                pipeline = "fact_first"
            else:
                pipeline = None
            q.generation_metadata = GenerationProvenance(
                model=self.generation_model,
                provider=llm_factory.provider_for_model(self.generation_model),
                prompt_version=prompt_version,
                # getattr: frontier models reject sampling params, so the
                # factory may construct the client without a temperature.
                generation_temperature=getattr(
                    self.generation_llm, "temperature", None
                ),
                pipeline=pipeline,
                reasoning_pattern=pattern_used,
                generation_flow=GENERATION_FLOW,
                extra={
                    "stage": "initial_generation",
                    "escape_hatch": feature_flags.v3_escape_hatch(),
                    "gen_craft_guards": feature_flags.gen_craft_guards(),
                    **(
                        {"plain_stem": PLAIN_STEM_VERSION}
                        if feature_flags.gen_plain_stem()
                        and prompt_version not in ("open", KIDS_PROMPT_VERSION)
                        else {}
                    ),
                    **(
                        {"checked_claims": CHECKED_CLAIMS_VERSION}
                        if feature_flags.gen_checked_claims()
                        else {}
                    ),
                    **(
                        {"why_interesting": why_interesting}
                        if why_interesting
                        else {}
                    ),
                },
            )
            # Extract self-critique if present (from V2/V3 CoT prompt)
            # This will be in the parsed data if using V2/V3 prompt

        # Founder blind rating 2026-09-03 — repair questions that recite their
        # own options inside the stem, for the same reason the answer
        # resolution below lives here: the rating arms (`run_d21_arms.py`,
        # `run_d21b_arms.py`, `bedrock_raw_sample.py`) call `_generate_batch`
        # directly and never reach `GenerationStage`, so a defect fixed only
        # in the stage would keep shipping to every blind rating.
        # `GenerationStage` still runs it — idempotent, and it is where the
        # counts are reported (same defence-in-depth as the craft gates).
        # Reported through `inline_options.collect()` when a caller opened one
        # (GenerationStage does, around its `generate_questions` call), so the
        # counts belong to that order and not to a singleton shared with every
        # other job in this worker.
        inline_options.apply_to_questions(questions)

        # D21b q45 (2026-08-26): resolve letter-key MCQ answers to option text
        # here, not only in GenerationStage — eval scripts call
        # `_generate_batch` directly and skip the stage. Unresolvable MCQs
        # are left as-is; the stage remains the drop/enforcement point.
        for q in questions:
            if q.possible_answers:
                resolved = resolve_mcq_answer(q.possible_answers, q.correct_answer)
                if resolved is not None:
                    q.correct_answer = resolved

        # #161 (D13): strip model-fabricated citations BEFORE attribution, so
        # a cleared slot can be re-filled with a genuine fact match below.
        self._enforce_citation_integrity(questions, source_facts)

        # Issue #72 — link each question to the specific source fact it was built
        # from (within this sub-batch's disjoint slice), so packs stop citing one
        # global URL for every question. Runs before dedup so a dropped duplicate
        # never strands its attribution.
        self._attribute_sources(questions, source_facts)

        # Dedup against gold standard to prevent verbatim copying
        questions = self._dedup_against_gold_standard(questions)

        # Warn if batch lacks structural diversity
        self._check_batch_diversity(questions)

        return questions

    async def _generate_mcq_batch_structured(
        self,
        *,
        count: int,
        difficulty: Optional[str],
        topics: Optional[List[str]],
        categories: Optional[List[str]],
        question_type: str,
        excluded_topics: Optional[List[str]],
        avoid_questions: Optional[List[str]],
        user_bad_examples: Optional[List[str]],
        source_facts: Optional[list],
        mcq_patterns: set[str],
    ) -> List[Question]:
        """Generate one MCQ sub-batch via structured output (#42 task 42.25).

        Replaces the free-text ``ainvoke`` + ``_parse_response`` round-trip
        (still used by the classic best-of-N path) with
        ``with_structured_output(MCQBatchOutput)`` so every returned
        question is a parse-time-guaranteed ``text_multichoice`` with
        populated ``possible_answers`` + key-letter ``correct_answer``.
        Prompt instructions alone could not beat the v3 template's
        ``possible_answers: null`` example — the root cause of the 2/13
        live MCQ yield; the schema makes the contract a parse-time
        guarantee.

        ``method="function_calling"`` (not langchain's default
        ``json_schema``) keeps the path gateway-agnostic: under
        ``LLM_GATEWAY=openrouter`` the model id becomes ``openai/gpt-4o``
        and function-calling is proxied reliably, whereas ``json_schema``
        proxying through OpenRouter is not guaranteed.

        Each MCQ sub-batch call samples its own gold/anti-pattern examples
        (founder call, 2026-08: per-call rotation) — ``_build_batch_prompt``
        is not handed a shared example pack, so the concurrent sub-batch
        calls each get an independent sample.
        """
        prompt, prompt_version, use_open, use_fact_first = self._build_batch_prompt(
            count=count,
            difficulty=difficulty,
            topics=topics,
            categories=categories,
            question_type=question_type,
            excluded_topics=excluded_topics,
            avoid_questions=avoid_questions,
            user_bad_examples=user_bad_examples,
            source_facts=source_facts,
            mcq_patterns=mcq_patterns,
            mcq_emphasis=True,
            # A4: structured output is bound below — the prompt must carry the
            # tool-schema note, not the prose-JSON contract, or the model gets
            # two conflicting output contracts.
            response_format_section=STRUCTURED_MCQ_FORMAT_NOTE,
        )

        # 2026-07-27 live-run F-a: `include_raw=True` so one invalid item can
        # no longer void its whole sub-batch. Without it, a single question
        # coming back as open `text` with `possible_answers: null` failed the
        # whole `MCQBatchOutput` parse and every valid sibling was discarded
        # with it (measured: 64/106 delivered, one batch collapsed to 4/16).
        # The raw tool-call args survive the failed parse, so we salvage
        # per-question below instead of hardening the prompt further.
        # tool_choice="auto": Fable 5.1 / Opus 5.5 reject a forced tool choice
        # (400); the format note above already tells the model to use the tool.
        structured_llm = self.generation_llm.with_structured_output(
            MCQBatchOutput, method="function_calling", include_raw=True, tool_choice="auto"
        )
        result = await self._ainvoke_generation(structured_llm, [
            HumanMessage(content=self._prompt_message_content(prompt))
        ])
        items = self._mcq_items_from_structured_result(result)

        default_category = categories[0] if categories else ""
        pinned_pattern = sorted(mcq_patterns)[0] if mcq_patterns else None

        questions: List[Question] = []
        for item in items:
            try:
                questions.append(
                    Question.from_dict(
                        {
                            "question": item.question,
                            "type": "text_multichoice",
                            "possible_answers": item.possible_answers,
                            "correct_answer": item.correct_answer,
                            "explanation": item.explanation,
                            "topic": item.topic or "General",
                            "category": item.category or default_category,
                            "difficulty": item.difficulty or difficulty or "medium",
                            "language_dependent": item.language_dependent,
                            "age_appropriate": item.age_appropriate,
                            "source_url": item.source_url,
                            "source_excerpt": item.source_excerpt,
                            "reasoning": {
                                "pattern_used": item.pattern_used or pinned_pattern,
                                # A4: craft guard "name the wrong assumption"
                                # is now observable on the structured path.
                                "why_interesting": item.why_interesting,
                            },
                        },
                        default_difficulty=difficulty or "medium",
                        default_category=default_category,
                    )
                )
            except Exception as e:
                print(f"Error building structured MCQ question: {e}")

        print(
            f"MCQ structured sub-batch ({pinned_pattern}) produced "
            f"{len(questions)} questions"
        )
        return self._finalize_questions(
            questions,
            prompt_version=prompt_version,
            use_open=use_open,
            use_fact_first=use_fact_first,
            source_facts=source_facts,
        )

    @staticmethod
    def _mcq_items_from_structured_result(result: Any) -> List[MCQQuestionItem]:
        """Per-question salvage for one MCQ sub-batch (2026-07-27 live-run F-a).

        With ``include_raw=True`` the structured chain returns
        ``{"raw": AIMessage, "parsed": MCQBatchOutput | None, "parsing_error"}``.
        When the batch parse succeeded, use it as-is. When it failed — one
        item with ``possible_answers: null`` is enough — re-validate each
        question in the raw tool-call args individually, keeping the valid
        siblings and dropping only the offender. A bare ``MCQBatchOutput``
        (no ``include_raw``) is accepted for callers/tests that stub the
        chain directly.
        """
        if isinstance(result, MCQBatchOutput):
            return list(result.questions)
        if not isinstance(result, dict):
            return []
        parsed = result.get("parsed")
        if isinstance(parsed, MCQBatchOutput):
            return list(parsed.questions)

        items: List[MCQQuestionItem] = []
        dropped = 0
        for call in getattr(result.get("raw"), "tool_calls", None) or []:
            args = call.get("args") if isinstance(call, dict) else None
            for raw_item in (args or {}).get("questions") or []:
                try:
                    items.append(MCQQuestionItem.model_validate(raw_item))
                except ValidationError:
                    dropped += 1
        if dropped:
            print(
                f"MCQ sub-batch salvage: dropped {dropped} invalid "
                f"question(s), kept {len(items)} valid sibling(s)"
            )
        return items

    @staticmethod
    def _strip_markdown_fences(content: str) -> str:
        """Remove ```json ... ``` wrappers that LLMs sometimes add around JSON."""
        content = content.strip()
        if content.startswith("```"):
            first_nl = content.find("\n")
            last_fence = content.rfind("```")
            if first_nl != -1 and last_fence > first_nl:
                content = content[first_nl + 1:last_fence].strip()
        return content

    @staticmethod
    def _jaccard_similarity(text_a: str, text_b: str) -> float:
        """Compute Jaccard word-overlap similarity between two texts."""
        words_a = set(text_a.lower().split())
        words_b = set(text_b.lower().split())
        if not words_a or not words_b:
            return 0.0
        intersection = len(words_a & words_b)
        union = len(words_a | words_b)
        return intersection / union if union else 0.0

    def _dedup_against_gold_standard(
        self, questions: List[Question], threshold: float = 0.80
    ) -> List[Question]:
        """Remove questions that are too similar to gold standard examples."""
        # Shared resolver: a fixed `parents[N]` path silently resolved to a
        # non-existent /data/examples in the Docker layout, making this whole
        # check a no-op in prod.
        gold_path = example_corpus_path("gold_standard.json")
        with gold_path.open("r", encoding="utf-8") as f:
            gold_examples = json.load(f)
        gold_texts = [ex.get("question", "") for ex in gold_examples]

        unique = []
        for q in questions:
            is_copy = False
            for gold_q in gold_texts:
                if self._jaccard_similarity(q.question, gold_q) > threshold:
                    print(f"  Dedup: removed near-copy of gold standard: {q.question[:60]}...")
                    is_copy = True
                    break
            if not is_copy:
                unique.append(q)
        return unique

    @staticmethod
    def _check_batch_diversity(questions: List[Question], threshold: float = 0.30) -> None:
        """Warn if more than threshold fraction of questions start with 'Which'."""
        if not questions:
            return
        which_count = sum(1 for q in questions if q.question.strip().startswith("Which"))
        ratio = which_count / len(questions)
        if ratio > threshold:
            print(
                f"  ⚠ Diversity warning: {which_count}/{len(questions)} "
                f"({ratio:.0%}) questions start with 'Which' (target: ≤{threshold:.0%})"
            )

    @staticmethod
    def _format_mcq_patterns_section(
        mcq_patterns: Optional[set[str]], mcq_emphasis: bool = False
    ) -> str:
        """Render the MCQ-activation block for `{mcq_patterns_section}`.

        Empty string when no patterns are configured so the prompt reads as
        if MCQ wasn't requested (the original non-MCQ behaviour). When
        patterns are present, we emit a single instruction block per
        pattern keyed by the exact snake_case label the routing helper
        (`pattern_routing.choose_question_type`) expects — drift between
        the two would silently downgrade MCQ output to free-form text.

        ``mcq_emphasis`` injects the hard MCQ quota (≥7 of every 10
        questions) plus an unconditional diversity-rule exemption directly
        into the section. The previous wording gated the exemption on "if
        the order prompt declares MULTIPLE-CHOICE EMPHASIS" — a condition
        the generation LLM can never observe, because the order prompt is
        not part of the generation prompt (#42 task 42.20 blocker, root
        cause D).

        Default (non-emphasis) orders get the #135 D5 batch composition
        instead: ~80% free-text / ~20% MCQ (``MCQ_TARGET_FRACTION``) — a
        soft target, not a quota (D3: guidance over guardrails).

        Issue #42 tasks 42.9b + 42.20 blocker fix; #135 D5 (2026-08-03).
        """
        if not mcq_patterns:
            return ""

        # Per-pattern emission contract. The keys MUST match
        # `PATTERNS_TO_MCQ`; the body tells the LLM what shape of
        # `possible_answers` and `correct_answer` to emit. Order is
        # deterministic so prompt caching stays warm across runs.
        recipes: dict[str, str] = {
            "true_false": (
                "frame the source fact as a single True/False claim "
                "(pick this directly — it is not numbered in the Pattern "
                "Library). Two options, e.g. "
                "`{\"a\": \"True\", \"b\": \"False\"}`, "
                "with `correct_answer` set to `\"a\"` or `\"b\"`."
            ),
            "odd_one_out": (
                "the MCQ form of Pattern Library #9 'The Odd One Out'. "
                "Four options labelled a/b/c/d, with `correct_answer` set to "
                "the key letter of the odd item. Put the reasoning in "
                "`explanation`. CRITICAL — the odd one must NOT be guessable "
                "from the surface form of the options. All four MUST look like "
                "the same kind of thing (all real people, all countries, all "
                "films, all animals, …) so the solver has to KNOW the hidden "
                "fact to pick it. NEVER make the odd one obviously different on "
                "its face — e.g. a cartoon character among real people, or a "
                "fictional name among historical ones — because then the "
                "question answers itself and tests nothing. The surprising fact "
                "that sets the odd one apart MUST be the point of the question, "
                "not a detail you reveal in `explanation`."
            ),
            "comparison_bet_older_larger": (
                "the MCQ form of Pattern Library #12 'The Comparison Bet' — "
                "which of two things wins on a surprising dimension (older / "
                "larger / heavier / faster / longer / closer / more populous / "
                "more valuable — A or B?). Two options A and B as "
                "`{\"a\": \"<option A>\", \"b\": \"<option B>\"}`, with "
                "`correct_answer` set to the key letter of the surprising "
                "winner."
            ),
            "year_guess": (
                "frame a date/era fact as 'in which year/decade?' (pick "
                "this directly — it is not numbered in the Pattern Library). "
                "Four plausible year/decade options labelled a/b/c/d, with "
                "`correct_answer` set to the key letter of the correct year."
            ),
            "order_of_magnitude": (
                "the driving-safe MCQ form of the Estimation pattern (pick "
                "this directly — it is not numbered in the Pattern Library). "
                "Frame a quantity (population, distance, age, count, size) as "
                "'roughly how many / how large?' Four NON-overlapping magnitude "
                "buckets labelled a/b/c/d (e.g. `{\"a\": \"hundreds\", "
                "\"b\": \"thousands\", \"c\": \"millions\", \"d\": "
                "\"billions\"}`), with `correct_answer` set to the key letter "
                "of the bucket the true value falls in."
            ),
        }

        lines = [
            "## Multiple-Choice Activation (pattern-driven)",
            "",
            "When you choose any of the patterns listed below, the question "
            "MUST be multiple-choice. You MUST:",
            "",
            "1. Set `reasoning.pattern_used` to the exact snake_case key "
            "(e.g. `true_false`, NOT `\"True/False Bet\"`).",
            "2. Set `type` to `text_multichoice`.",
            "3. Emit `possible_answers` per the shape described below.",
            "4. Set `correct_answer` to the key letter (`\"a\"`, `\"b\"`, …), "
            "not the value.",
            "5. When Source Facts are provided, set `source_url` to the exact "
            "URL of the ONE fact this question was built from (copy it "
            "verbatim from that fact's Source line — never a sibling fact's "
            "URL) and `source_excerpt` to the snippet from that same fact "
            "that confirms the answer.",
            "",
            "**These patterns are selectable choices, not just the numbered "
            "Pattern Library.** `odd_one_out` and `comparison_bet_older_larger` "
            "are the MCQ forms of Library patterns 9 and 12; `true_false`, "
            "`year_guess` and `order_of_magnitude` are MCQ patterns in their "
            "own right — choose them directly even though they are not numbered "
            "in the Library above, and emit `reasoning.pattern_used` as the "
            "exact snake_case key.",
            "",
            "**Distractor quality rule (all MCQ patterns):** every distractor "
            "must be plausible. NEVER include a throwaway wrong option, NEVER "
            "let one option give away the answer through length / specificity, "
            "NEVER include the correct answer as a substring of a distractor.",
            "",
        ]
        if mcq_emphasis:
            lines += [
                "**MULTIPLE-CHOICE EMPHASIS (this order):** at least 7 of "
                "every 10 questions in this batch MUST use one of the "
                "patterns listed below. Those patterns are EXEMPT from the "
                "PATTERN DIVERSITY RULE's per-pattern cap for this order — "
                "repeating them is expected and correct. Emit "
                "`possible_answers` for every question using one of them.",
                "",
            ]
        else:
            lines += [
                "**Batch composition (default):** aim for roughly "
                f"{MCQ_TARGET_FRACTION:.0%} of the batch — about 1 in 5 "
                "questions — using one of the MCQ patterns below; keep the "
                "rest free-text. A soft target, not a quota: never force a "
                "fact into an MCQ shape it doesn't suit.",
                "",
            ]
        lines += [
            "**Patterns that require MCQ:**",
            "",
        ]
        for key in sorted(mcq_patterns):
            recipe = recipes.get(
                key,
                "four plausible options labelled a/b/c/d, with "
                "`correct_answer` set to the key letter.",
            )
            lines.append(f"- `{key}` — {recipe}")
        return "\n".join(lines)

    @staticmethod
    def _extract_pattern_used(
        provenance: Optional[GenerationProvenance],
    ) -> Optional[str]:
        """Lift the LLM-emitted `reasoning.pattern_used` out of `extra`.

        `Question.from_dict` puts the parsed `reasoning` dict into
        `generation_metadata` as-is; `GenerationProvenance` routes it to
        `extra["reasoning"]` via `_absorb_unknown_keys`. This helper
        normalises the lookup so `_generate_batch` can pass the value
        into the typed `reasoning_pattern` slot.

        Issue #42 task 42.9b.
        """
        if provenance is None:
            return None
        reasoning = provenance.extra.get("reasoning")
        if not isinstance(reasoning, dict):
            return None
        pattern = reasoning.get("pattern_used")
        return pattern if isinstance(pattern, str) and pattern else None

    @staticmethod
    def _extract_reasoning_field(
        provenance: Optional[GenerationProvenance], key: str
    ) -> Optional[str]:
        """A string field out of the parsed ``reasoning`` dict, if present."""
        if provenance is None:
            return None
        reasoning = provenance.extra.get("reasoning")
        if not isinstance(reasoning, dict):
            return None
        value = reasoning.get(key)
        return value if isinstance(value, str) and value else None

    @staticmethod
    def _format_facts_section(facts: list) -> str:
        """Format a list of Fact objects into a text section for the prompt.

        Args:
            facts: List of Fact objects (or dicts with 'text', 'source_url', etc.)

        Returns:
            Formatted string of numbered facts for injection into the prompt
        """
        lines = []
        for i, fact in enumerate(facts, 1):
            # Support both Fact dataclass objects and plain dicts
            if hasattr(fact, "text"):
                text = fact.text
                source_url = getattr(fact, "source_url", None)
                source_name = getattr(fact, "source_name", "unknown")
                topic = getattr(fact, "topic", "General")
                surprise = getattr(fact, "surprise_rating", 5.0)
            elif isinstance(fact, dict):
                text = fact.get("text", "")
                source_url = fact.get("source_url")
                source_name = fact.get("source_name", "unknown")
                topic = fact.get("topic", "General")
                surprise = fact.get("surprise_rating", 5.0)
            else:
                continue

            line = f"**Fact {i}** [Topic: {topic}, Surprise: {surprise}/10]"
            line += f"\n  {text}"
            if source_url:
                line += f"\n  Source: {source_name} ({source_url})"
            else:
                line += f"\n  Source: {source_name}"
            lines.append(line)

        return "\n\n".join(lines)

    @staticmethod
    def _render_question_for_judge(question: Question) -> str:
        """One-block rendering of a question for judge prompts.

        A3 (2026-07-30): judges must see the OPTIONS and the resolved answer
        TEXT — an MCQ scored against a bare key letter made surprise and
        factual-confidence judgments noise.
        """
        _, answer_text = resolve_correct_answer(
            question.correct_answer, question.possible_answers
        )
        lines = [f"Q: {question.question}"]
        if question.possible_answers:
            opts = " | ".join(
                f"{str(k).lower()}) {v}"
                for k, v in question.possible_answers.items()
            )
            lines.append(f"Options: {opts}")
        lines.append(f"Answer: {answer_text}")
        if question.explanation:
            lines.append(f"Explanation: {question.explanation}")
        return "\n".join(lines)

    _PAIRWISE_PROMPT = """You are choosing the better of two trivia questions for a spoken quiz. Each question is read aloud and answered by voice, so it must land on a single listen.

Judge on substance, in this order: the reveal (does the answer overturn an assumption worth retelling?), fairness (a reasoning path besides recall; for MCQ, plausible-but-eliminable options), one-listen clarity, retellability. Ignore superficial polish differences.

QUESTION A:
{a}

QUESTION B:
{b}

Respond in JSON only:
{{"winner": "A" or "B", "reason": "<one short sentence>"}}"""

    def _parse_pairwise_winner(self, content: str) -> Optional[str]:
        """'A' | 'B' from a pairwise verdict, else None (pair is skipped)."""
        text = self._strip_markdown_fences(content)
        start = text.find("{")
        end = text.rfind("}") + 1
        if start == -1 or end <= start:
            return None
        try:
            data = json.loads(text[start:end])
        except json.JSONDecodeError:
            return None
        winner = str(data.get("winner", "")).strip().upper()
        return winner if winner in ("A", "B") else None

    async def _select_top_pairwise(
        self,
        questions_with_scores: List[tuple],
        count: int,
    ) -> List[Question]:
        """Absolute-score prefilter, then pairwise refinement (review C).

        Judges rank pairs far better than they place absolute scores, so the
        final ordering comes from pairwise wins among the top ``2*count``
        absolute-scored candidates (ties broken by absolute score). Pairing is
        a deterministic ring — full round-robin when small enough, otherwise
        each candidate meets its ring-nearest peers
        (``feature_flags.duel_ring_neighbours()`` — 3 since 2026-08-03, #135
        D6 call-count diet, was 5; ``DUEL_RING_NEIGHBOURS`` env restores it);
        A/B presentation order
        alternates to cancel position bias. A failed/unparseable verdict skips
        that pair only. Candidates whose critique failed (score None) sort
        behind every scored candidate and never displace one.
        """

        def _abs_key(item: tuple) -> float:
            score = item[1]
            return -1.0 if score is None else float(score)

        ordered = sorted(questions_with_scores, key=_abs_key, reverse=True)
        if count <= 0:
            return []
        if len(ordered) <= count:
            return [q for q, _ in ordered]

        shortlist = ordered[: min(2 * count, len(ordered))]
        n = len(shortlist)
        pairs: set[tuple[int, int]] = set()
        if n * (n - 1) // 2 <= 80:
            pairs = {(i, j) for i in range(n) for j in range(i + 1, n)}
        else:
            ring = feature_flags.duel_ring_neighbours()
            for i in range(n):
                for d in range(1, ring + 1):
                    j = (i + d) % n
                    pairs.add((min(i, j), max(i, j)))

        sem = asyncio.Semaphore(8)

        async def _judge_pair(i: int, j: int, flip: bool) -> Optional[int]:
            a_idx, b_idx = (j, i) if flip else (i, j)
            prompt = self._PAIRWISE_PROMPT.format(
                a=self._render_question_for_judge(shortlist[a_idx][0]),
                b=self._render_question_for_judge(shortlist[b_idx][0]),
            )
            try:
                async with sem:
                    response = await self.critique_llm.ainvoke(
                        [HumanMessage(content=prompt)]
                    )
            except Exception as exc:  # noqa: BLE001 — judge call boundary
                print(f"Pairwise judge call failed (pair skipped): {exc!r}")
                return None
            winner = self._parse_pairwise_winner(llm_factory.message_text(response))
            if winner is None:
                print("Pairwise judge verdict unparseable (pair skipped)")
                return None
            return a_idx if winner == "A" else b_idx

        outcomes = await asyncio.gather(
            *(
                _judge_pair(i, j, flip=bool((i + j) % 2))
                for (i, j) in sorted(pairs)
            )
        )
        wins = [0] * n
        for w in outcomes:
            if w is not None:
                wins[w] += 1

        ranked = sorted(
            range(n),
            key=lambda idx: (wins[idx], _abs_key(shortlist[idx])),
            reverse=True,
        )
        return [shortlist[idx][0] for idx in ranked[:count]]

    async def _critique_question(self, question: Question) -> Optional[Dict[str, Any]]:
        """Critique a question using the LLM judge.

        Returns critique data ({"overall_score": …, "scores": {…}, "verdict":
        …, …}) or **None** after one retry — never a fabricated neutral score.
        A6 (2026-07-30): the old parse-failure fallback returned
        ``overall_score: 5.0, verdict: "acceptable"``, silently ranking failed
        judgments as average; callers now handle None explicitly.
        """
        if question.possible_answers:
            options_block = " | ".join(
                f"{str(k).lower()}) {v}"
                for k, v in question.possible_answers.items()
            )
        else:
            options_block = "(not multiple-choice)"
        _, answer_text = resolve_correct_answer(
            question.correct_answer, question.possible_answers
        )
        critique_prompt = self.critique_template.format(
            question=question.question,
            correct_answer=answer_text,
            options_block=options_block,
            explanation=question.explanation or "(none provided)",
            question_type=question.type,
            difficulty=question.difficulty,
            topic=question.topic,
        )

        for attempt in (1, 2):
            try:
                response = await self.critique_llm.ainvoke([
                    HumanMessage(content=critique_prompt)
                ])
                critique_content = self._strip_markdown_fences(llm_factory.message_text(response))
                start = critique_content.find('{')
                end = critique_content.rfind('}') + 1
                if start == -1 or end <= start:
                    print(
                        f"No JSON in critique response (attempt {attempt}) "
                        f"for: {question.question[:60]}..."
                    )
                    continue

                critique_data = json.loads(critique_content[start:end])
                critique_data["critique_model"] = self.critique_model

                # Score normalization: if all dimensions scored >8, likely inflated
                scores = critique_data.get("scores", {})
                if scores and all(v > 8 for v in scores.values() if isinstance(v, (int, float))):
                    original = critique_data.get("overall_score", 0)
                    critique_data["overall_score"] = max(0, original - 0.5)
                    critique_data["score_normalized"] = True
                    critique_data["original_score"] = original

                return critique_data

            except Exception as e:  # noqa: BLE001 — judge call boundary
                print(f"Critique attempt {attempt} failed: {e}")

        return None

    def _parse_response(
        self,
        content: str,
        default_difficulty: str = "medium",
        default_category: str = ""
    ) -> List[Question]:
        """Parse LLM response into Question objects.

        Supports both V1 and V2 formats (V2 includes reasoning and self_critique).

        Args:
            content: LLM response content
            default_difficulty: Default difficulty
            default_category: Default category

        Returns:
            List of Question objects
        """
        questions = []

        try:
            # Strip markdown code fences that LLMs sometimes wrap around JSON
            content = self._strip_markdown_fences(content)

            if self.verbose:
                print(f"  [verbose] Raw response preview: {content[:200]}...")

            # Extract JSON
            start = content.find('{')
            end = content.rfind('}') + 1

            if start == -1 or end <= start:
                print(f"No JSON found in response: {content[:200]}...")
                return []

            json_str = content[start:end]
            try:
                data = json.loads(json_str)
            except json.JSONDecodeError as decode_error:
                # #167 — Entertainment otázky z nedávneho diania: a single
                # unescaped `"` inside one title (pop-culture titles produce
                # them often) made this one whole-batch `json.loads` fail and
                # sank all ~29 questions of the batch. Salvage the individually
                # parseable question objects instead; if salvage finds nothing
                # we re-raise into the existing handler and behave as before.
                questions_data = self._salvage_question_objects(json_str, decode_error)
                if not questions_data:
                    raise
            else:
                # Handle both formats
                if "questions" in data:
                    questions_data = data["questions"]
                elif "question" in data:
                    questions_data = [data]
                else:
                    print(f"Unexpected JSON structure: {data}")
                    return []

            # Convert to Question objects
            for q_data in questions_data:
                try:
                    if self.verbose:
                        has_fields = {k: k in q_data for k in ("reasoning", "self_critique", "surprise_factor")}
                        print(f"  [verbose] Question fields: {has_fields}")
                    question = Question.from_dict(
                        q_data,
                        default_difficulty=default_difficulty,
                        default_category=default_category,
                    )
                    self._check_answer_explanation_consistency(question)
                    questions.append(question)
                except Exception as e:
                    print(f"Error parsing question: {e}")
                    continue

        except json.JSONDecodeError as e:
            print(f"JSON decode error: {e}")
            print(f"Content: {content[:500]}...")
        except Exception as e:
            print(f"Error parsing response: {e}")

        return questions

    # ------------------------------------------------------------------
    # #167 — per-question salvage for a malformed generation batch
    # ------------------------------------------------------------------

    @staticmethod
    def _scan_object_spans(text: str) -> List[tuple]:
        """String-aware brace scan → spans of every balanced ``{...}`` object.

        Returns ``(start, end, depth)`` triples, ``depth`` being the nesting
        level the object's opening brace sits at (root object = 0, a question
        object inside ``{"questions": [...]}`` = 2). String state and backslash
        escapes are tracked so braces inside string values never move the depth
        — a naive regex would split on those and is why this is hand-rolled.

        An unescaped inner quote desynchronises the *string* state for the rest
        of that value, but titles do not contain braces, so the structural depth
        stays correct and the damage is confined to the one broken object.
        """
        spans: List[tuple] = []
        stack: List[tuple] = []
        depth = 0
        in_string = False
        escaped = False
        for i, ch in enumerate(text):
            if in_string:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_string = False
                continue
            if ch == '"':
                in_string = True
            elif ch in "{[":
                if ch == "{":
                    stack.append((i, depth))
                depth += 1
            elif ch in "}]":
                depth -= 1
                if depth < 0:
                    # Structurally broken beyond repair — keep what we found.
                    break
                if ch == "}" and stack:
                    obj_start, obj_depth = stack.pop()
                    spans.append((obj_start, i + 1, obj_depth))
        spans.sort(key=lambda span: span[0])
        return spans

    @staticmethod
    def _escape_inner_quotes(text: str) -> str:
        """Escape quotes that sit *inside* a JSON string value.

        A `"` encountered while inside a string is treated as the string's
        terminator only when the next non-whitespace character is one of
        ``, : } ]`` (or end of input) — i.e. it is in a position where JSON
        structure may legally continue. Anything else is an inner quote and
        gets a backslash. Character content is preserved exactly; the result is
        re-validated by ``json.loads``, so a mis-detection degrades to "not
        salvaged" rather than to a silently wrong question.
        """
        out: List[str] = []
        in_string = False
        escaped = False
        for i, ch in enumerate(text):
            if in_string:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    j = i + 1
                    while j < len(text) and text[j].isspace():
                        j += 1
                    nxt = text[j] if j < len(text) else ""
                    if nxt in (",", ":", "}", "]", ""):
                        in_string = False
                    else:
                        out.append("\\")
            elif ch == '"':
                in_string = True
            out.append(ch)
        return "".join(out)

    @staticmethod
    def _snippet(text: str) -> str:
        """One-line, length-capped excerpt of a payload, safe for a log line."""
        return re.sub(r"\s+", " ", text).strip()[:120]

    def _salvage_question_objects(
        self,
        json_str: str,
        decode_error: json.JSONDecodeError,
    ) -> List[Dict[str, Any]]:
        """Recover the individually parseable question objects from a batch
        whose whole-batch ``json.loads`` failed.

        Only ever called on the failure branch (which returned ``[]`` before),
        so it can add questions but never remove any. Each candidate object is
        parsed on its own; one bounded repair attempt (inner-quote escaping) is
        made for the ones that fail. Returns ``[]`` when nothing is recoverable,
        which puts the caller back on today's behaviour.
        """
        by_depth: Dict[int, List[tuple]] = {}
        for start, end, depth in self._scan_object_spans(json_str):
            # Depth 0 is the whole batch — the thing that just failed to parse.
            # Question objects sit at depth 2 in the canonical
            # `{"questions": [ … ]}` reply; the small window tolerates one extra
            # wrapper level without ever scanning nested sub-objects such as
            # `reasoning`.
            if 1 <= depth <= 3:
                by_depth.setdefault(depth, []).append((start, end))

        # Objects sharing a depth never nest, so the shallowest level that
        # yields a real question object *is* the question-array level.
        for depth in sorted(by_depth):
            salvaged: List[Dict[str, Any]] = []
            lost: List[tuple] = []
            for start, end in by_depth[depth]:
                raw = json_str[start:end]
                obj, item_error = self._parse_question_object(raw)
                if obj is not None:
                    salvaged.append(obj)
                elif '"question"' in raw:
                    lost.append((item_error, raw))
            if not salvaged:
                continue
            for item_error, raw in lost:
                logger.warning(
                    "Salvage: dropped 1 unparseable question object (%s) — "
                    "snippet: %s",
                    item_error,
                    self._snippet(raw),
                )
            logger.warning(
                "Batch JSON was malformed (%s) — salvaged %d of %d question "
                "objects, %d lost",
                decode_error,
                len(salvaged),
                len(salvaged) + len(lost),
                len(lost),
            )
            return salvaged

        return []

    def _parse_question_object(
        self, raw: str
    ) -> tuple:
        """Parse one candidate object; one bounded inner-quote repair retry.

        Returns ``(question_dict, None)`` or ``(None, error)``.
        """
        error: Optional[Exception] = None
        repaired = self._escape_inner_quotes(raw)
        for attempt in (raw, repaired) if repaired != raw else (raw,):
            try:
                obj = json.loads(attempt)
            except json.JSONDecodeError as exc:
                error = exc
                continue
            if isinstance(obj, dict) and "question" in obj:
                return obj, None
            error = ValueError("object has no 'question' key")
        return None, error

    def _check_answer_explanation_consistency(self, question: Question) -> None:
        """Log a warning if explanation text doesn't mention the correct answer."""
        if not question.explanation:
            return
        answer_str = str(question.correct_answer).lower().strip()
        if len(answer_str) <= 50 and answer_str not in question.explanation.lower():
            print(
                f"  ⚠ Answer/explanation mismatch: answer '{question.correct_answer}' "
                f"not found in explanation for: {question.question[:80]}..."
            )

