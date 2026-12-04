"""SQLAlchemy ORM tables for quiz-pack-api (issue #33 Task 1.5).

The four core tables — `questions`, `generation_orders`, `generation_jobs`,
`question_packs` — plus the `append_step` JSONB-array-append helper.

Importing this package side-effects registration of every model on
``Base.metadata``; ``alembic/env.py`` and the test fixture rely on that.
"""

from .factcheck_spend import FactCheckSpend
from .job import JOB_STATUSES, GenerationJob, append_step
from .order import ORDER_STATUSES, GenerationOrder
from .pack import QuestionPack
from .question import (
    EMBEDDING_DIM,
    PIPELINE_OWNED_COLUMNS,
    REVIEW_STATUSES,
    QuestionRow,
    question_to_row,
    row_to_question,
)
from .rating import RATING_SOURCES, Rating, RatingBatch
from .revoked_transaction import RevokedTransaction
from .translation import (
    TRANSLATION_STATUSES,
    QuestionTranslation,
    QuestionTranslationCorrection,
)

__all__ = [
    "EMBEDDING_DIM",
    "FactCheckSpend",
    "GenerationJob",
    "GenerationOrder",
    "JOB_STATUSES",
    "ORDER_STATUSES",
    "PIPELINE_OWNED_COLUMNS",
    "QuestionPack",
    "QuestionRow",
    "QuestionTranslation",
    "QuestionTranslationCorrection",
    "RATING_SOURCES",
    "REVIEW_STATUSES",
    "Rating",
    "RatingBatch",
    "RevokedTransaction",
    "TRANSLATION_STATUSES",
    "append_step",
    "question_to_row",
    "row_to_question",
]
