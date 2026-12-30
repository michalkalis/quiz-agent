"""Question model with support for multiple question types."""

import uuid
from datetime import datetime
from typing import Dict, List, Literal, Optional, Union, Any
from typing_extensions import NotRequired, TypedDict
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_serializer,
    model_validator,
)


# #236 — the child age bands a question can be WRITTEN for (`Question.age_band`).
# Same strings as the custom-pack order's `audience` (quiz-pack-api
# `app/audience.py`, a test keeps the two equal).
AGE_BANDS: tuple[str, ...] = ("kids_4_6", "kids_7_9", "kids_10_12")

QuestionType = Literal["text", "text_multichoice", "audio", "image", "video"]
_ALLOWED_QUESTION_TYPES: frozenset[str] = frozenset(
    {"text", "text_multichoice", "audio", "image", "video"}
)

# #242: the category key prefix of the free rotating extra categories. Their
# questions are served only to a session that asks for that category by key.
EXTRA_CATEGORY_PREFIX = "extra-"


class GenerationProvenance(BaseModel):
    """Typed provenance for AI-generated questions.

    Replaces the legacy free-form ``generation_metadata: Dict[str, Any]`` shape.
    Unknown keys from legacy payloads (e.g. ``ai_score``, ``ai_reasoning``,
    ``self_critique``, image-pipeline fields) are preserved in ``extra`` so old
    rows round-trip losslessly through parse → dump.
    """

    model_config = ConfigDict(extra="ignore")

    model: Optional[str] = None
    provider: Optional[str] = None
    prompt_version: Optional[str] = None
    pipeline: Optional[str] = None  # "fact_first" | "v2_cot" | "themed" | "kids"
    generation_flow: Optional[str] = None  # pipeline lineage, e.g. "fun-redesign-72"
    generation_temperature: Optional[float] = None
    critique_model: Optional[str] = None
    critique_score: Optional[float] = None
    reasoning_pattern: Optional[str] = None
    fact_ids: List[str] = Field(default_factory=list)
    extra: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None

    @model_validator(mode="before")
    @classmethod
    def _absorb_unknown_keys(cls, data: Any) -> Any:
        """Move any non-field keys into ``extra`` so dict input is lossless."""
        if not isinstance(data, dict):
            return data
        known = set(cls.model_fields.keys())
        cleaned: Dict[str, Any] = {}
        leftover: Dict[str, Any] = dict(data.get("extra") or {})
        for k, v in data.items():
            if k == "extra":
                continue
            if k in known:
                cleaned[k] = v
            else:
                leftover[k] = v
        if leftover:
            cleaned["extra"] = leftover
        return cleaned


class Question(BaseModel):
    """Question stored in the pgvector question store with semantic embeddings.

    Supports multiple question types: text, text_multichoice, audio, image, video
    """

    # Identifiers
    id: str = Field(..., description="Unique question ID (e.g., 'q_abc123')")

    # Question content
    question: str = Field(..., description="The question text")
    type: str = Field(
        "text",
        description="Question type: text | text_multichoice | audio | image | video",
    )

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: str) -> str:
        if value not in _ALLOWED_QUESTION_TYPES:
            raise ValueError(
                f"Question.type must be one of "
                f"{sorted(_ALLOWED_QUESTION_TYPES)}; got {value!r}"
            )
        return value

    # Answers (flexible for multiple choice or text)
    possible_answers: Optional[Dict[str, str]] = Field(
        None, description="For multiple choice: {'a': 'Paris', 'b': 'London', ...}"
    )
    correct_answer: Union[str, List[str]] = Field(
        ...,
        description="Correct answer: 'Paris' or identifier 'a' or ['a', 'c'] for multi-select",
    )

    # Alternative acceptable answers (for text questions)
    alternative_answers: List[str] = Field(
        default_factory=list,
        description="Alternative acceptable answers: ['paris', 'paris france']",
    )

    # Open/logical-branch short answer (issue #46 D7). For open-shape questions
    # (mechanism/cause/puzzle) whose full answer lives in ``explanation``, this
    # holds the short gettable gist the evaluator scores against. None for
    # closed-shape questions, which keep their canonical ``correct_answer``.
    headline_answer: Optional[str] = Field(
        None,
        description="Short gettable gist for open-shape questions; scored by the evaluator. None for closed questions.",
    )

    # Classification
    topic: str = Field(..., description="Topic: Geography, History, Science, etc.")
    category: str = Field(
        ...,
        description=(
            "Interest category the app's picker filters on (science-nature, "
            "history, geography-world, movies-music, sports, food-everyday, "
            "entertainment — "
            "see CATEGORY_TAXONOMY in the quiz-agent admin API); custom packs "
            "may carry free-form categories, reached via pack selection."
        ),
    )
    difficulty: str = Field(..., description="Difficulty: easy | medium | hard")
    tags: List[str] = Field(
        default_factory=list,
        description="Additional tags: ['europe', 'capitals', 'france']",
    )
    # #128 — the flag is about TRUTH surviving literal translation, not only
    # about orthography. "A murder of crows" is a real English collective noun
    # whose Slovak literal rendering ("vražda") is a fabricated fact, so idioms,
    # proverbs, collective nouns and English-only naming quirks are all
    # language-dependent even though none of them is wordplay.
    language_dependent: bool = Field(
        False,
        description=(
            "True if the fact holds only as an English lexical convention and breaks "
            "under literal translation: wordplay, spelling, letter counts, acronyms, "
            "collective nouns ('a murder of crows'), idioms, proverbs, naming quirks"
        ),
    )
    age_appropriate: Optional[str] = Field(
        None,
        description="Minimum recommended age band: 'all' | '8+' | '12+' | '16+'. None = unrated (legacy).",
    )
    # #236 — NOT `age_appropriate`: that says "suitable from this age", this
    # says "written for this child band" (vocabulary, length, shape). The
    # ordinary quiz and the daily challenge never serve a row that carries one;
    # only a session that asks for exactly this band does.
    age_band: Optional[str] = Field(
        None,
        description=(
            "Child age band the question is written for: 'kids_4_6' | "
            "'kids_7_9' | 'kids_10_12' (AGE_BANDS). None = an ordinary question."
        ),
    )
    language: Optional[str] = Field(
        None,
        description="BCP-47 language tag of the question text (e.g. 'en', 'sk', 'cs'). None = legacy/unspecified.",
    )

    # Pack ownership (NULL = global library, per #32 D7)
    pack_id: Optional[str] = Field(
        None,
        description="UUID of the QuestionPack this question belongs to. None = curated/global question.",
    )
    prompt_seed: Optional[str] = Field(
        None,
        description="Deterministic 16-char hash of (prompt + language + category + theme); groups questions from one user prompt.",
    )

    # Metadata
    created_at: datetime = Field(default_factory=datetime.now)
    created_by: Optional[str] = Field(None, description="Admin user ID")
    source: str = Field(
        "generated", description="Source: generated | manual | imported"
    )
    source_url: Optional[str] = Field(
        None, description="URL to source article or reference"
    )
    source_excerpt: Optional[str] = Field(
        None, description="Brief excerpt from source (1-2 sentences max)"
    )

    # Quality metrics
    usage_count: int = Field(0, description="Times used in quizzes")
    user_ratings: Dict[str, int] = Field(
        default_factory=dict,
        description="User ratings: {'user_1': 5, 'user_2': 4} (1-5 scale)",
    )

    # Review workflow
    review_status: str = Field(
        "pending_review",
        description="Status: pending_review | approved | rejected | needs_revision",
    )
    reviewed_by: Optional[str] = Field(None, description="Reviewer user ID")
    reviewed_at: Optional[datetime] = Field(None, description="When reviewed")
    review_notes: Optional[str] = Field(None, description="Reviewer feedback and notes")

    # Detailed quality ratings (used during review)
    quality_ratings: Optional[Dict[str, int]] = Field(
        None,
        description="Detailed ratings: {'surprise_factor': 4, 'clarity': 5, 'universal_appeal': 4, 'creativity': 5} (1-5 scale)",
    )

    # Generation metadata (for AI-generated questions). Typed as
    # GenerationProvenance; legacy dicts coerce via the sub-model's
    # before-validator (unknown keys land in ``extra``).
    generation_metadata: Optional[GenerationProvenance] = Field(
        None,
        description="Typed AI generation provenance (model, prompt_version, critique_score, fact_ids, ...).",
    )

    # Per-question accounting (sum of LLM call costs)
    cost_cents: Optional[int] = Field(
        None,
        description="Cost in cents to generate this question (sum of LLM call costs).",
    )

    # Media (for audio/image/video types)
    media_url: Optional[str] = Field(None, description="URL to audio/image/video file")
    image_subtype: Optional[str] = Field(
        None,
        description="Image question subtype: silhouette | blind_map | hint_image | emoji",
    )
    media_duration_seconds: Optional[int] = Field(
        None, description="Duration for audio/video"
    )

    # Explanation
    explanation: Optional[str] = Field(
        None, description="Optional educational context or explanation"
    )

    # Embedding cache (for performance optimization)
    embedding: Optional[List[float]] = Field(
        None,
        description="Cached embedding vector (1536-dim for text-embedding-3-small)",
    )
    embedding_model: Optional[str] = Field(
        None,
        description="Model that produced ``embedding`` (e.g. 'text-embedding-3-small').",
    )
    embedding_dim: Optional[int] = Field(
        None,
        description="Dimensionality of ``embedding`` (e.g. 1536). Useful when swapping embedding models.",
    )
    # #170 coverage-driven dedup (D8) — all optional, unread until the matching
    # feature flag is ON. `question_to_row` mirrors them 1:1.
    subtopic: Optional[str] = Field(
        None,
        description="Coverage-map cell within `category` (approved taxonomy, app/generation/subtopics.json); assigned at generation, never classified afterwards.",
    )
    answer_key: Optional[str] = Field(
        None,
        description="Normalized correct answer (dedup `_normalize_answer`) for the per-category repeated-answer cap.",
    )
    embedding_qa: Optional[List[float]] = Field(
        None,
        description="Question+answer embedding (second column; `embedding` stays the retrieval vector).",
    )
    embedding_qa_model: Optional[str] = Field(
        None, description="Model that produced ``embedding_qa``."
    )

    # Time-sensitive question support
    expires_at: Optional[datetime] = None
    freshness_tag: Optional[str] = None  # e.g., "2024-news", "trending-feb-2024"
    # #195 — fresh-question selection boost: until this instant the live
    # retriever weighs the question higher in its final pick. `None` = never
    # boosted; a far-future sentinel = permanently boosted. Unlike
    # `expires_at` it never hides the question — after the window it simply
    # behaves like an ordinary one.
    boost_until: Optional[datetime] = None
    # #206 — the country a "local" question is tied to (ISO 3166-1 alpha-2,
    # lowercase, e.g. "sk", "cz", "us"): answering needs knowledge people from
    # that one country have and others generally do not (city transport,
    # domestic TV, national holidays). `None` = universal, which is also every
    # row the local-scope classifier has not labelled yet. A player who opts
    # out of local questions gets only `None` rows.
    local_scope: Optional[str] = None

    def is_expired(self) -> bool:
        """Check if this question has expired."""
        if self.expires_at is None:
            return False
        from datetime import timezone

        now = datetime.now(timezone.utc)
        expires = self.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        return now > expires

    def calculate_avg_rating(self) -> float:
        """Calculate average rating from user_ratings dict."""
        if not self.user_ratings:
            return 0.0
        return sum(self.user_ratings.values()) / len(self.user_ratings)

    def calculate_quality_score(self) -> float:
        """Calculate overall quality score from detailed quality_ratings (1-5 scale)."""
        if not self.quality_ratings:
            return 0.0
        return sum(self.quality_ratings.values()) / len(self.quality_ratings)

    def is_approved(self) -> bool:
        """Check if question is approved for use in quizzes."""
        return self.review_status == "approved"

    def needs_review(self) -> bool:
        """Check if question needs human review."""
        return self.review_status in ["pending_review", "needs_revision"]

    def get_ai_score(self) -> Optional[float]:
        """Get AI-generated quality score if available.

        Reads ``critique_score`` (new typed field) first, falling back to
        legacy ``ai_score`` stored in ``extra`` for pre-Phase-1 rows.
        """
        if not self.generation_metadata:
            return None
        if self.generation_metadata.critique_score is not None:
            return self.generation_metadata.critique_score
        legacy = self.generation_metadata.extra.get("ai_score")
        return legacy if isinstance(legacy, (int, float)) else None

    @classmethod
    def from_dict(
        cls,
        data: Dict[str, Any],
        source: str = "generated",
        default_difficulty: str = "medium",
        default_category: str = "general",
    ) -> "Question":
        """Create a Question from a dict (e.g. LLM output or JSON import).

        Handles:
        - Basic fields with sensible defaults
        - V2 CoT metadata (reasoning, self_critique, quality_ratings)
        - Flattened self_critique (GPT-4o sometimes puts dimensions at top level)

        Args:
            data: Question data dict
            source: Source identifier (generated, imported, manual)
            default_difficulty: Fallback difficulty
            default_category: Fallback category
        """
        question_id = data.get("id", f"temp_{uuid.uuid4().hex[:8]}")

        # Extract V2 CoT fields
        reasoning = data.get("reasoning", {})
        self_critique = data.get("self_critique", {})

        # Handle flattened self_critique (GPT-4o edge case)
        if not self_critique and "surprise_factor" in data:
            self_critique = {
                k: data[k]
                for k in (
                    "surprise_factor",
                    "universal_appeal",
                    "clever_framing",
                    "educational_value",
                    "answerability",
                    "overall_score",
                )
                if k in data
            }
            if "self_critique_reasoning" in data:
                self_critique["reasoning"] = data["self_critique_reasoning"]

        # Build generation metadata
        generation_metadata: Optional[Dict[str, Any]] = None
        quality_ratings: Optional[Dict[str, int]] = None

        if reasoning or self_critique:
            generation_metadata = {}
            if reasoning:
                generation_metadata["reasoning"] = reasoning
            if self_critique:
                generation_metadata["self_critique"] = self_critique
                generation_metadata["ai_score"] = self_critique.get("overall_score", 0)
                generation_metadata["ai_reasoning"] = self_critique.get("reasoning", "")
                quality_ratings = {
                    "surprise_factor": self_critique.get("surprise_factor", 0),
                    "universal_appeal": self_critique.get("universal_appeal", 0),
                    "clever_framing": self_critique.get("clever_framing", 0),
                    "educational_value": self_critique.get("educational_value", 0),
                    "answerability": self_critique.get("answerability", 0),
                }

        # Use explicitly provided generation_metadata/quality_ratings if present
        if "generation_metadata" in data and data["generation_metadata"]:
            generation_metadata = data["generation_metadata"]
        if "quality_ratings" in data and data["quality_ratings"]:
            quality_ratings = data["quality_ratings"]

        # Issue #46 task 46.B4c — the open/lateral-puzzle prompt
        # (question_generation_open.md) may emit `correct_answer: null`, but the
        # field is required (str|list) and iOS decodes it non-null. Resolve the
        # conflict by falling back to the short `headline_answer` gist (D7) so a
        # puzzle satisfies the contract without a schema/iOS change.
        correct_answer = data.get("correct_answer")
        if correct_answer in (None, "") and data.get("headline_answer"):
            correct_answer = data["headline_answer"]
        elif correct_answer is None:
            correct_answer = ""

        return cls(
            id=question_id,
            question=data.get("question", ""),
            type=data.get("type", "text"),
            possible_answers=data.get("possible_answers"),
            correct_answer=correct_answer,
            alternative_answers=data.get("alternative_answers", []),
            headline_answer=data.get("headline_answer"),
            topic=data.get("topic", "General"),
            category=data.get("category", default_category),
            difficulty=data.get("difficulty", default_difficulty),
            tags=data.get("tags", []),
            language_dependent=data.get("language_dependent", False),
            local_scope=data.get("local_scope"),
            age_appropriate=data.get("age_appropriate"),
            media_url=data.get("media_url"),
            image_subtype=data.get("image_subtype"),
            explanation=data.get("explanation"),
            source=data.get("source", source),
            source_url=data.get("source_url"),
            source_excerpt=data.get("source_excerpt"),
            review_status=data.get("review_status", "pending_review"),
            quality_ratings=quality_ratings,
            generation_metadata=generation_metadata,
        )

    class Config:
        json_schema_extra = {
            "example": {
                "id": "q_abc123",
                "question": "What is the capital of France?",
                "type": "text",
                "possible_answers": None,
                "correct_answer": "Paris",
                "alternative_answers": ["paris", "paris france"],
                "topic": "Geography",
                "category": "adults",
                "difficulty": "easy",
                "tags": ["europe", "capitals", "france"],
                "created_at": "2025-12-11T10:00:00Z",
                "source": "generated",
                "usage_count": 0,
                "user_ratings": {"user_1": 5, "user_2": 4},
            }
        }


class PublicQuestionWire(TypedDict):
    """Exact JSON wire shape of a question sent to clients (iOS hand-mirrors it).

    Required keys are always present (some as JSON null); ``NotRequired`` keys
    are *omitted* when unset — iOS distinguishes by key absence, not null.
    Used as the ``PublicQuestion`` serializer return type so the OpenAPI
    serialization schema shows the true wire contract.
    """

    id: str
    question: str
    type: str
    possible_answers: Optional[Dict[str, str]]
    difficulty: str
    topic: str
    category: str
    source_url: Optional[str]
    source_excerpt: Optional[str]
    media_url: NotRequired[str]
    image_subtype: NotRequired[str]
    explanation: NotRequired[str]
    age_appropriate: NotRequired[str]
    generated_by: NotRequired[str]
    review_badge: NotRequired[str]
    translation_language: NotRequired[str]
    review_note: NotRequired[str]
    option_labels: NotRequired[Dict[str, str]]
    media_credit: NotRequired[Dict[str, str]]
    fact_checked: NotRequired[bool]


def has_fact_check_record(question: "Question") -> bool:
    """True only when the stored evidence shows this question passed the web
    fact-check (#256.2), the same record `machine_approval_block_reason` reads.

    Fail-closed: every missing or odd piece reads as "not checked". The
    evidence is ``generation_metadata.extra`` written by the pack pipeline's
    ``VerificationStage`` (corpus and custom-pack questions alike): tier
    ``web``, verdict ok, confidence at least 0.5, not held for review. A
    question without a source link is never marked, and neither is one with
    no stored provenance (hand-written or imported without the pipeline).
    """
    if not (question.source_url or "").strip():
        return False
    provenance = question.generation_metadata
    if provenance is None:
        return False
    extra = provenance.extra or {}
    if extra.get("factcheck_tier") != "web":
        return False
    if extra.get("verified") is not True or extra.get("held_for_review"):
        return False
    score = extra.get("verification_score")
    if isinstance(score, bool) or not isinstance(score, (int, float)):
        return False
    return score >= 0.5


class PublicQuestion(BaseModel):
    """Client-facing projection of ``Question`` — the typed question payload.

    Deliberately has **no field** for ``correct_answer``, ``headline_answer``
    (or any other internal-only data: review workflow, embeddings, ratings,
    provenance beyond ``generated_by``), so the answer cannot leak into a
    serialized response. ``headline_answer`` is the short answer gist the
    evaluator actually scores against (``AnswerEvaluator``:
    ``headline_answer or correct_answer``) — shipping it *with the question*
    handed the client the answer before it was answered (#133 V8). It reaches
    iOS only post-answer, on the evaluation payload. Wire-compatible with the
    legacy hand-built dict from
    ``app.serializers.question_to_dict``: every dump goes through the custom
    serializer below, which reproduces that dict's exact keys and optionality
    (see ``PublicQuestionWire``).
    """

    id: str
    question: str
    type: str
    possible_answers: Optional[Dict[str, str]] = None
    difficulty: str
    topic: str
    category: str
    source_url: Optional[str] = None
    source_excerpt: Optional[str] = None
    media_url: Optional[str] = None
    image_subtype: Optional[str] = None
    explanation: Optional[str] = None
    age_appropriate: Optional[str] = None
    generated_by: Optional[str] = None
    # ── TestFlight-only review surface (#176) ──────────────────────────────
    # How this exact text was vouched for, so the founder can tell a
    # human-approved question from a machine-approved translation — or a
    # machine-*rejected* one — while playing, not only on the rating web.
    # Stamped by `app.review_badge.apply_review_badge` onto the serialized dict
    # when `session.build_channel == "testflight"`; for every App Store client
    # all three stay None and the keys are absent from the wire, so that payload
    # is byte-identical to pre-#176.
    review_badge: Optional[str] = None
    translation_language: Optional[str] = None
    review_note: Optional[str] = None
    # #185 G: option key → the label the player sees and says ("1".."4"; the
    # voice reads ordinal words when the options are themselves numbers). Derived from the
    # served options by the app (``app.evaluation.mcq_matcher.option_labels``);
    # MCQ only, absent otherwise. Additive: clients that predate it ignore it.
    option_labels: Optional[Dict[str, str]] = None
    # #267: author, licence and source of a sound question's clip, for the credit
    # shown with the result. Absent for our own sounds and every other type.
    media_credit: Optional[Dict[str, str]] = None
    # #256.2: true ONLY when a stored record shows the question passed the web
    # fact-check (`has_fact_check_record`). Unlike `review_badge` it reaches App
    # Store clients too. Additive and absent (never null/false) otherwise.
    fact_checked: Optional[bool] = None

    @classmethod
    def from_question(cls, question: Question) -> "PublicQuestion":
        """Project a full ``Question`` onto the public contract."""
        return cls(
            id=question.id,
            question=question.question,
            type=question.type,
            possible_answers=question.possible_answers,
            difficulty=question.difficulty,
            topic=question.topic,
            category=question.category,
            source_url=question.source_url,
            source_excerpt=question.source_excerpt,
            media_url=question.media_url,
            image_subtype=question.image_subtype,
            explanation=question.explanation,
            age_appropriate=question.age_appropriate,
            generated_by=(
                question.generation_metadata.model
                if question.generation_metadata
                else None
            ),
            fact_checked=True if has_fact_check_record(question) else None,
        )

    @model_serializer(mode="plain")
    def _serialize_wire(self) -> PublicQuestionWire:
        """Reproduce the legacy dict exactly: fixed keys always present (null
        allowed), optional keys omitted when falsy — never emitted as null."""
        wire: PublicQuestionWire = {
            "id": self.id,
            "question": self.question,
            "type": self.type,
            "possible_answers": self.possible_answers,
            "difficulty": self.difficulty,
            "topic": self.topic,
            "category": self.category,
            "source_url": self.source_url,
            "source_excerpt": self.source_excerpt,
        }
        if self.media_url:
            wire["media_url"] = self.media_url
        if self.image_subtype:
            wire["image_subtype"] = self.image_subtype
        if self.explanation:
            wire["explanation"] = self.explanation
        if self.age_appropriate:
            wire["age_appropriate"] = self.age_appropriate
        if self.generated_by:
            wire["generated_by"] = self.generated_by
        if self.review_badge:
            wire["review_badge"] = self.review_badge
        if self.translation_language:
            wire["translation_language"] = self.translation_language
        if self.review_note:
            wire["review_note"] = self.review_note
        if self.option_labels:
            wire["option_labels"] = self.option_labels
        if self.media_credit:
            wire["media_credit"] = self.media_credit
        if self.fact_checked:
            wire["fact_checked"] = True
        return wire
