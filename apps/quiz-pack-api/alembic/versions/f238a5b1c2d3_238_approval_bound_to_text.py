"""Approval bound to the exact text (#238 — question QA gates, F5).

An approval is a verdict on one exact text. Before this, an edit after approval
(prod d4d813af: the stem rewritten 10-23, the answer no longer fitting) kept the
row `approved` and playing, because nothing tied the verdict to the words.

- `questions.approval_fingerprint` / `question_translations.approval_fingerprint`:
  sha256 over the player-visible fields (question, options, answer, headline
  answer, explanation) plus the gate that approved it (`reviewed_by` for a
  question, `translation-gate` for a translation). NULL on every row that is
  not approved. Computed by the database itself, so no writer can store a
  stale one.
- `questions.approval_revoked`: why the last approval was taken away (reason,
  who, changed fields, the old fingerprint, staled translations, when).
- Triggers: an approved row whose visible text changes drops to
  `pending_review` (a translation to `pending`) whatever wrote it, Python or
  raw SQL. Any English text change also marks the approved translations
  `stale` and drops their languages from `approved_languages`, like
  `PgvectorQuestionStore.upsert` already did, but now for every writer.

Live-DB safety (~3,400 rows): the DDL takes only brief locks and gives up after
`lock_timeout` instead of queueing the game's reads behind it; the backfill runs
afterwards in committed batches, so it only ever holds row locks. The backfill
stamps fingerprints and changes no status: text is untouched, so the trigger has
nothing to demote. Downgrade removes triggers, functions and columns; it cannot
restore a status the trigger lowered after the upgrade (those rows carry
`approval_revoked`, which goes with the column, so read them out first).

Revision ID: f238a5b1c2d3
Revises: d256a3c4e5f6
Create Date: 2026-12-04
"""

import sqlalchemy as sa
from alembic import op

revision = "f238a5b1c2d3"
down_revision = "d256a3c4e5f6"
branch_labels = None
depends_on = None

BATCH = 500
TRANSLATION_GATE = "translation-gate"

FINGERPRINT_FN = """
CREATE OR REPLACE FUNCTION question_approval_fingerprint(
    gate text, question text, possible_answers jsonb, correct_answer jsonb,
    headline_answer text, explanation text
) RETURNS text LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT encode(sha256(convert_to(jsonb_build_array(
        gate, question, possible_answers, correct_answer, headline_answer, explanation
    )::text, 'UTF8')), 'hex')
$$;
"""

QUESTIONS_FN = """
CREATE OR REPLACE FUNCTION questions_bind_approval_to_text() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    changed text[] := '{}';
    staled text[];
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.question IS DISTINCT FROM OLD.question THEN changed := changed || 'question'::text; END IF;
        IF NEW.possible_answers IS DISTINCT FROM OLD.possible_answers THEN changed := changed || 'possible_answers'::text; END IF;
        IF NEW.correct_answer IS DISTINCT FROM OLD.correct_answer THEN changed := changed || 'correct_answer'::text; END IF;
        IF NEW.headline_answer IS DISTINCT FROM OLD.headline_answer THEN changed := changed || 'headline_answer'::text; END IF;
        IF NEW.explanation IS DISTINCT FROM OLD.explanation THEN changed := changed || 'explanation'::text; END IF;
        -- Translations were approved against the old English text (#168 DD3).
        IF cardinality(changed) > 0 OR NEW.alternative_answers IS DISTINCT FROM OLD.alternative_answers THEN
            WITH s AS (
                UPDATE question_translations SET status = 'stale', updated_at = now()
                WHERE question_id = NEW.id AND status = 'approved' RETURNING language
            ) SELECT array_agg(language) INTO staled FROM s;
            IF staled IS NOT NULL THEN
                NEW.approved_languages := ARRAY(
                    SELECT l FROM unnest(NEW.approved_languages) AS l WHERE l <> ALL (staled));
            END IF;
        END IF;
        IF OLD.review_status = 'approved' AND NEW.review_status = 'approved'
           AND cardinality(changed) > 0 THEN
            NEW.review_status := 'pending_review';
            NEW.approval_revoked := jsonb_build_object(
                'reason', coalesce(nullif(current_setting('quiz.text_edit_reason', true), ''),
                                   'text changed after approval by a direct write'),
                'actor', nullif(current_setting('quiz.text_edit_actor', true), ''),
                'fields', to_jsonb(changed),
                'approved_by', OLD.reviewed_by,
                'approval_fingerprint', OLD.approval_fingerprint,
                'stale_translations', to_jsonb(coalesce(staled, '{}')),
                'at', now());
        END IF;
    END IF;
    IF NEW.review_status = 'approved' THEN
        NEW.approval_fingerprint := question_approval_fingerprint(
            coalesce(NEW.reviewed_by, ''), NEW.question, NEW.possible_answers,
            NEW.correct_answer, NEW.headline_answer, NEW.explanation);
    ELSE
        NEW.approval_fingerprint := NULL;
    END IF;
    RETURN NEW;
END $$;
"""

TRANSLATIONS_FN = f"""
CREATE OR REPLACE FUNCTION question_translations_bind_approval_to_text() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    changed text[] := '{{}}';
BEGIN
    IF TG_OP = 'UPDATE' AND OLD.status = 'approved' AND NEW.status = 'approved' THEN
        IF NEW.question IS DISTINCT FROM OLD.question THEN changed := changed || 'question'::text; END IF;
        IF NEW.possible_answers IS DISTINCT FROM OLD.possible_answers THEN changed := changed || 'possible_answers'::text; END IF;
        IF NEW.correct_answer IS DISTINCT FROM OLD.correct_answer THEN changed := changed || 'correct_answer'::text; END IF;
        IF NEW.headline_answer IS DISTINCT FROM OLD.headline_answer THEN changed := changed || 'headline_answer'::text; END IF;
        IF NEW.explanation IS DISTINCT FROM OLD.explanation THEN changed := changed || 'explanation'::text; END IF;
        IF cardinality(changed) > 0 THEN
            NEW.status := 'pending';
            NEW.verification := NEW.verification || jsonb_build_object('approval_revoked',
                jsonb_build_object(
                    'reason', coalesce(nullif(current_setting('quiz.text_edit_reason', true), ''),
                                       'text changed after approval by a direct write'),
                    'actor', nullif(current_setting('quiz.text_edit_actor', true), ''),
                    'fields', to_jsonb(changed),
                    'approval_fingerprint', OLD.approval_fingerprint,
                    'at', now()));
            UPDATE questions SET approved_languages = array_remove(approved_languages, NEW.language)
            WHERE id = NEW.question_id;
        END IF;
    END IF;
    IF NEW.status = 'approved' THEN
        NEW.approval_fingerprint := question_approval_fingerprint(
            '{TRANSLATION_GATE}', NEW.question, NEW.possible_answers,
            to_jsonb(NEW.correct_answer), NEW.headline_answer, NEW.explanation);
    ELSE
        NEW.approval_fingerprint := NULL;
    END IF;
    RETURN NEW;
END $$;
"""

# `UPDATE OF`: only statements naming a visible, status or fingerprint column run
# the trigger, so usage/embedding/category writes pay nothing. Naming the
# fingerprint column means a hand-set value is recomputed, never trusted.
QUESTIONS_TRIGGER = """
CREATE TRIGGER trg_questions_bind_approval_to_text
BEFORE INSERT OR UPDATE OF question, possible_answers, correct_answer, headline_answer,
    explanation, alternative_answers, review_status, reviewed_by, approval_fingerprint
ON questions FOR EACH ROW EXECUTE FUNCTION questions_bind_approval_to_text();
"""

TRANSLATIONS_TRIGGER = """
CREATE TRIGGER trg_question_translations_bind_approval_to_text
BEFORE INSERT OR UPDATE OF question, possible_answers, correct_answer, headline_answer,
    explanation, status, approval_fingerprint
ON question_translations FOR EACH ROW
EXECUTE FUNCTION question_translations_bind_approval_to_text();
"""

# Re-assigning the column runs the trigger, which stamps it from the row's own
# text; text is not touched, so nothing is demoted or staled.
BACKFILL = {
    "questions": "UPDATE questions SET approval_fingerprint = NULL WHERE id IN ("
    "SELECT id FROM questions WHERE review_status = 'approved' "
    "AND approval_fingerprint IS NULL LIMIT :n)",
    "question_translations": "UPDATE question_translations SET approval_fingerprint = NULL "
    "WHERE id IN (SELECT id FROM question_translations WHERE status = 'approved' "
    "AND approval_fingerprint IS NULL LIMIT :n)",
}


def upgrade() -> None:
    # Fail fast instead of queueing every game read behind an ACCESS EXCLUSIVE
    # request that waits for a long transaction; the deploy can simply retry.
    op.execute("SET LOCAL lock_timeout = '5s'")
    # Re-runnable: the DDL commits before the backfill, so a backfill failure
    # leaves the schema in place with the revision unstamped; the retry must
    # pass over what exists. The backfill only touches rows still NULL.
    op.execute("ALTER TABLE questions ADD COLUMN IF NOT EXISTS approval_fingerprint VARCHAR(64)")
    op.execute("ALTER TABLE questions ADD COLUMN IF NOT EXISTS approval_revoked JSONB")
    op.execute(
        "ALTER TABLE question_translations ADD COLUMN IF NOT EXISTS approval_fingerprint VARCHAR(64)"
    )
    op.execute(FINGERPRINT_FN)
    op.execute(QUESTIONS_FN)
    op.execute(TRANSLATIONS_FN)
    op.execute("DROP TRIGGER IF EXISTS trg_questions_bind_approval_to_text ON questions")
    op.execute(QUESTIONS_TRIGGER)
    op.execute(
        "DROP TRIGGER IF EXISTS trg_question_translations_bind_approval_to_text "
        "ON question_translations"
    )
    op.execute(TRANSLATIONS_TRIGGER)
    # Commit the DDL (and its locks) before touching rows; each batch then
    # commits on its own and holds only the row locks of its 500 rows.
    with op.get_context().autocommit_block():
        bind = op.get_bind()
        for table, sql in BACKFILL.items():
            for _ in range(1000):  # bound: 500k rows, far above the corpus
                if bind.execute(sa.text(sql), {"n": BATCH}).rowcount == 0:
                    break
            else:
                raise RuntimeError(f"{table}: approval fingerprint backfill did not finish")


def downgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("DROP TRIGGER IF EXISTS trg_question_translations_bind_approval_to_text ON question_translations")
    op.execute("DROP TRIGGER IF EXISTS trg_questions_bind_approval_to_text ON questions")
    op.execute("DROP FUNCTION IF EXISTS question_translations_bind_approval_to_text()")
    op.execute("DROP FUNCTION IF EXISTS questions_bind_approval_to_text()")
    op.execute(
        "DROP FUNCTION IF EXISTS question_approval_fingerprint(text, text, jsonb, jsonb, text, text)"
    )
    op.drop_column("question_translations", "approval_fingerprint")
    op.drop_column("questions", "approval_revoked")
    op.drop_column("questions", "approval_fingerprint")
