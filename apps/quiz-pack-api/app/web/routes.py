"""Web UI routes for question management."""

import json
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Form
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
import os
from datetime import datetime

from quiz_shared.models.question import Question
from ..api.deps import require_admin
from ..db.session import get_session
from ..generation.storage import QuestionStorage

# Setup templates
current_dir = os.path.dirname(__file__)
templates_dir = os.path.join(current_dir, "templates")
templates = Jinja2Templates(directory=templates_dir)

# Initialize storage
storage = QuestionStorage()

# Create router — every /web route is admin-gated (#65).
router = APIRouter(prefix="/web", tags=["web"], dependencies=[Depends(require_admin)])


@router.get("/", response_class=HTMLResponse)
async def home(
    request: Request,
    status: Optional[str] = None,
    difficulty: Optional[str] = None,
    topic: Optional[str] = None
):
    """Home page with question list."""
    # Build filters
    filters = {}
    if status:
        filters["review_status"] = status

    # Search questions
    questions = storage.search_questions(
        difficulty=difficulty,
        topic=topic,
        filters=filters,
        limit=1000
    )

    # Calculate quality scores separately (Pydantic models don't allow arbitrary attributes)
    quality_scores = {}
    for q in questions:
        quality_scores[q.id] = q.calculate_quality_score() if q.quality_ratings else None

    # Get stats
    all_questions = storage.get_all_questions(limit=2000)
    stats = {
        "total": len(all_questions),
        "pending": sum(1 for q in all_questions if q.review_status == "pending_review"),
        "approved": sum(1 for q in all_questions if q.review_status == "approved"),
        "rejected": sum(1 for q in all_questions if q.review_status == "rejected"),
    }

    return templates.TemplateResponse(request, "home.html", {
        "questions": questions,
        "quality_scores": quality_scores,
        "stats": stats,
        "filter_status": status,
        "filter_difficulty": difficulty,
        "filter_topic": topic,
        "active_page": "home"
    })


@router.get("/import", response_class=HTMLResponse)
async def import_page(request: Request):
    """Import page."""
    return templates.TemplateResponse(request, "import.html", {
        "active_page": "import"
    })


@router.post("/import", response_class=HTMLResponse)
async def import_questions(
    request: Request,
    json_data: str = Form(...),
    source: str = Form("chatgpt"),
    skip_duplicates: Optional[str] = Form(None)
):
    """Import questions as pending review (does NOT touch ChromaDB)."""
    try:
        data = json.loads(json_data)

        if "questions" in data:
            questions_data = data["questions"]
        else:
            questions_data = [data]

        added = 0
        for q_data in questions_data:
            question = Question.from_dict(q_data, source=source)
            if storage.add_pending(question):
                added += 1

        message = f"Imported {added} questions to pending review."
        if added < len(questions_data):
            message += f" ({len(questions_data) - added} failed.)"

        return templates.TemplateResponse(request, "import.html", {
            "active_page": "import",
            "message": message,
            "message_type": "success"
        })

    except json.JSONDecodeError as e:
        return templates.TemplateResponse(request, "import.html", {
            "active_page": "import",
            "message": f"Invalid JSON: {str(e)}",
            "message_type": "error"
        })
    except Exception as e:
        return templates.TemplateResponse(request, "import.html", {
            "active_page": "import",
            "message": f"Import failed: {str(e)}",
            "message_type": "error"
        })


@router.get("/review", response_class=HTMLResponse)
async def review_list(request: Request):
    """Review page - redirect to first pending question."""
    pending = storage.list_pending(status="pending_review", limit=1)

    if pending:
        return RedirectResponse(url=f"/web/review/{pending[0].id}", status_code=302)
    else:
        return templates.TemplateResponse(request, "review.html", {
            "question": None,
            "active_page": "review"
        })


@router.get("/review/{question_id}", response_class=HTMLResponse)
async def review_question(request: Request, question_id: str):
    """Review a specific question."""
    question = storage.get_question(question_id)

    if not question:
        return RedirectResponse(url="/web/review", status_code=302)

    pending = storage.list_pending(status="pending_review", limit=1000)
    total_pending = len(pending)
    current_index = next((i + 1 for i, q in enumerate(pending) if q.id == question_id), 1)

    return templates.TemplateResponse(request, "review.html", {
        "question": question,
        "current_index": current_index,
        "total_pending": total_pending,
        "active_page": "review"
    })


@router.post("/review/{question_id}", response_class=HTMLResponse)
async def submit_review(
    request: Request,
    question_id: str,
    status: str = Form(...),
    surprise_factor: int = Form(...),
    clarity: int = Form(...),
    universal_appeal: int = Form(...),
    creativity: int = Form(...),
    review_notes: str = Form("")
):
    """Submit a review for a question (reject/needs revision only, #41)."""
    if status == "approved":
        # Approval retired with the ChromaDB decommission (#41 D4); the
        # future #42/#30 review flow promotes to pgvector.
        return HTMLResponse(
            content="Approval is retired (#41 ChromaDB decommission). "
                    "The future review flow (#42/#30) writes approved questions "
                    "to pgvector. Use Reject / Needs revision, or go back.",
            status_code=410,
        )

    question = storage.get_question(question_id)

    if not question:
        return RedirectResponse(url="/web/review", status_code=302)

    # Snapshot the queue BEFORE mutating so the redirect lands on a still-pending row.
    all_pending = storage.list_pending(status="pending_review", limit=1000)

    next_question = None
    for i, q in enumerate(all_pending):
        if q.id == question_id and i + 1 < len(all_pending):
            next_question = all_pending[i + 1]
            break
    if not next_question:
        next_question = next((q for q in all_pending if q.id != question_id), None)

    question.reviewed_by = "admin"  # TODO: Get from auth
    question.reviewed_at = datetime.now()
    question.review_notes = review_notes if review_notes else None
    question.quality_ratings = {
        "surprise_factor": surprise_factor,
        "clarity": clarity,
        "universal_appeal": universal_appeal,
        "creativity": creativity
    }

    question.review_status = status
    storage.update_question(question)

    if next_question:
        return RedirectResponse(url=f"/web/review/{next_question.id}", status_code=303)
    else:
        return RedirectResponse(url="/web/review", status_code=303)


@router.get("/stats", response_class=HTMLResponse)
async def stats_page(request: Request):
    """Statistics page."""
    # Get all questions
    all_questions = storage.get_all_questions(limit=2000)

    # Calculate stats
    pending = sum(1 for q in all_questions if q.review_status == "pending_review")
    approved = sum(1 for q in all_questions if q.review_status == "approved")
    rejected = sum(1 for q in all_questions if q.review_status == "rejected")
    needs_revision = sum(1 for q in all_questions if q.review_status == "needs_revision")

    # Calculate average quality score for approved questions
    approved_questions = [q for q in all_questions if q.review_status == "approved"]
    quality_scores = [q.calculate_quality_score() for q in approved_questions if q.quality_ratings]
    avg_quality = sum(quality_scores) / len(quality_scores) if quality_scores else None

    stats = {
        "total": len(all_questions),
        "pending_review": pending,
        "approved": approved,
        "rejected": rejected,
        "needs_revision": needs_revision,
        "avg_quality_score": avg_quality
    }

    return templates.TemplateResponse(request, "stats.html", {
        "stats": stats,
        "active_page": "stats"
    })


# #255 — players report a problem with a question. The table belongs to
# quiz-agent (migration 0026), so it is read with plain SQL like the other
# shared tables (pack_reuse.py), never mapped here. Question text comes from
# the player's language translation when there is one, else the base question.
_REPORTS_SQL = text(
    """
    SELECT r.question_id, r.subject_id, r.language, r.build_channel, r.reasons,
           r.text, r.player_answer, r.verdict, r.created_at,
           COALESCE(
               (SELECT t.question FROM question_translations t
                 WHERE t.question_id = q.id AND t.language = r.language
                 LIMIT 1),
               q.question
           ) AS question_text,
           COALESCE(
               (SELECT COALESCE(t.headline_answer, t.correct_answer)
                  FROM question_translations t
                 WHERE t.question_id = q.id AND t.language = r.language
                 LIMIT 1),
               q.headline_answer,
               q.correct_answer #>> '{}'
           ) AS correct_answer,
           q.source_url
      FROM question_reports r
      LEFT JOIN questions q ON q.id::text = r.question_id
     ORDER BY r.created_at DESC
    """
)

REASON_LABELS = {
    "wrong_fact": "Odpoveď alebo fakt nesedí",
    "source": "Problém so zdrojom",
    "answer_rejected": "Moju odpoveď to neuznalo",
    "unclear": "Otázka je nejasná",
    "many_answers": "Viac odpovedí je správnych",
    "gives_away": "Otázka prezrádza odpoveď",
    "language": "Chyba v jazyku alebo preklade",
    "repeated": "Táto otázka už bola",
}

VERDICT_LABELS = {"correct": "uznaná", "incorrect": "neuznaná"}


def players_label(n: int) -> str:
    """Slovak plural: 1 hráč, 2-4 hráči, 5+ hráčov."""
    return "hráč" if n == 1 else "hráči" if 2 <= n <= 4 else "hráčov"


def safe_http_url(url) -> str | None:
    """Only http(s) sources become links; anything else (javascript:, data:)
    is dropped so a bad source value can never turn into a clickable script."""
    url = (url or "").strip()
    return url if url.lower().startswith(("http://", "https://")) else None


# (#255, 255.5) accounts that gave themself the point for an answer the app did
# not accept; account_id is the same value as question_reports.subject_id.
_ACCEPTED_SQL = text("SELECT DISTINCT account_id, question_id FROM answer_acceptances")


def group_reports(
    rows, hide_testers: bool, accepted: set[tuple[str, str]] = frozenset()
) -> list[dict]:
    """One entry per question: distinct reporting accounts (desc), then newest.

    Counting accounts (a set), not rows, keeps the number "people" even if one
    account ever has several rows. Reports with no reason are plain flags.
    """
    groups: dict[str, dict] = {}
    for r in rows:
        tester = r["build_channel"] == "testflight"
        if hide_testers and tester:
            continue
        g = groups.setdefault(r["question_id"], {
            "question_id": r["question_id"],
            "question_text": r["question_text"],
            "correct_answer": r["correct_answer"],
            "source_url": safe_http_url(r["source_url"]),
            "language": r["language"],
            "accounts": set(),
            "reasons": {},
            "flags_only": 0,
            "texts": [],
            "answers": [],
            "testers": 0,
            "bare_took_point": 0,
            "latest": r["created_at"],
        })
        g["accounts"].add(r["subject_id"])
        reasons = list(r["reasons"] or [])
        if not reasons:
            g["flags_only"] += 1
        for reason in reasons:
            g["reasons"][reason] = g["reasons"].get(reason, 0) + 1
        took = (r["subject_id"], r["question_id"]) in accepted
        if took and not r["text"] and not (r["player_answer"] or r["verdict"]):
            g["bare_took_point"] += 1  # no line of its own to carry the badge
        if r["text"]:
            g["texts"].append({
                "text": r["text"],
                "tester": tester,
                "took_point": took,
            })
        if r["player_answer"] or r["verdict"]:
            g["answers"].append({
                "answer": r["player_answer"],
                "verdict": VERDICT_LABELS.get(r["verdict"], r["verdict"]),
                "took_point": took,
            })
        if tester:
            g["testers"] += 1
        g["latest"] = max(g["latest"], r["created_at"])
    out = []
    for g in groups.values():
        g["count"] = len(g["accounts"])
        g["players_label"] = players_label(g["count"])
        g["reason_list"] = sorted(
            ((REASON_LABELS.get(k, k), n) for k, n in g["reasons"].items()),
            key=lambda kv: (-kv[1], kv[0]),
        )
        g["took_point"] = any(
            (a, g["question_id"]) in accepted for a in g["accounts"]
        )
        out.append(g)
    out.sort(key=lambda g: (-g["count"], -g["latest"].timestamp()))
    return out


# Pulled questions (#255, 255.4): written by quiz-agent after 3 different
# reporters. Same SQL semantics as quiz-agent's set_pull_status; not imported.
_PULLED_SQL = text(
    "SELECT question_id, pulled_at FROM question_pulls WHERE status = 'pulled'"
)
_DECIDED_SQL = text(
    """
    SELECT p.question_id, p.status, p.decided_at,
           (SELECT q.question FROM questions q WHERE q.id::text = p.question_id) AS question_text
      FROM question_pulls p
     WHERE p.status IN ('returned', 'retired') AND p.decided_at IS NOT NULL
     ORDER BY p.decided_at DESC
     LIMIT 20
    """
)
_DECIDE_SQL = text(
    "UPDATE question_pulls SET status = :status, decided_at = now()"
    " WHERE question_id = :qid AND status = 'pulled'"
)
DECISION_LABELS = {"returned": "vrátená", "retired": "vyradená"}


@router.get("/reports", response_class=HTMLResponse)
async def reports_page(
    request: Request,
    session: AsyncSession = Depends(get_session),
    hide_testers: bool = False,
):
    """Founder page: reported questions, most-reported first (#255)."""
    rows = (await session.execute(_REPORTS_SQL)).mappings().all()
    accepted = {
        (r["account_id"], r["question_id"])
        for r in (await session.execute(_ACCEPTED_SQL)).mappings().all()
    }
    pulled_at = {
        r["question_id"]: r["pulled_at"]
        for r in (await session.execute(_PULLED_SQL)).mappings().all()
    }
    decided = [
        {**r, "label": DECISION_LABELS.get(r["status"], r["status"])}
        for r in (await session.execute(_DECIDED_SQL)).mappings().all()
    ]
    # A pulled question stays visible whatever the tester filter says: the
    # founder has to decide it.
    pulled = []
    for g in group_reports(rows, False, accepted):
        if g["question_id"] in pulled_at:
            g["pulled_at"] = pulled_at.pop(g["question_id"])
            pulled.append(g)
    for qid, at in pulled_at.items():  # pulled, but no report row left to show
        pulled.append({
            "question_id": qid, "question_text": None, "correct_answer": None,
            "source_url": None, "language": "?", "count": 0, "players_label": "hráčov",
            "latest": at, "pulled_at": at, "testers": 0, "reason_list": [],
            "flags_only": 0, "texts": [], "answers": [],
        })
    pulled_ids = {g["question_id"] for g in pulled}
    groups = [
        g
        for g in group_reports(rows, hide_testers, accepted)
        if g["question_id"] not in pulled_ids
    ]
    groups.sort(key=lambda g: not g["took_point"])  # stable: old order kept in each group
    return templates.TemplateResponse(request, "reports.html", {
        "groups": groups,
        "pulled": pulled,
        "decided": decided,
        "hide_testers": hide_testers,
        "active_page": "reports",
    })


@router.post("/reports/pulls/{question_id}/{decision}")
async def decide_pull(
    question_id: str,
    decision: str,
    session: AsyncSession = Depends(get_session),
):
    """Founder's decision on a pulled question: return it to draws or retire
    it. Only a row still `pulled` changes, so a second click is a no-op."""
    status = {"return": "returned", "retire": "retired"}.get(decision)
    if status is None:
        raise HTTPException(status_code=404)
    await session.execute(_DECIDE_SQL, {"status": status, "qid": question_id})
    await session.commit()
    return RedirectResponse(url="/web/reports", status_code=303)


