"""Wire models of the daily challenge (#205). New fields only ride on new
endpoints or as optional fields, so the live 1.0 app is unaffected."""

from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class CrowdStrip(BaseModel):
    """The strip under the correct answer on the result card."""

    kind: Literal["first", "rare", "plain", "hard"] = Field(
        description="first = nobody else answered yet; rare/hard = at most 30 % "
        "of others knew (correct / wrong answer); plain = a common correct answer"
    )
    text: str = Field(description="Ready to show, in the session language")
    others: int = Field(description="Other players who answered this question today")
    knew: int = Field(description="How many of them knew it")


class DailyBestHit(BaseModel):
    question_id: str
    question: str
    answer: str
    rare: bool = Field(description="At most 30 % of others knew it")
    text: str = Field(description="Crowd line for it, e.g. 'Vedeli to len 2 z 9.'")


class DailyQuestionReview(BaseModel):
    """One question of a finished challenge, to re-read later (#251)."""

    question_id: str
    question: str = Field(description="As the player saw it, in the play language")
    answer: str = Field(description="The correct answer")
    explanation: Optional[str] = None
    source_url: Optional[str] = None
    knew: Optional[bool] = Field(
        default=None, description="Knew it, missed it, or null if never answered"
    )


class DailySummary(BaseModel):
    """A finished challenge, computed live on every request."""

    score: int
    total: int
    marks: List[Optional[bool]] = Field(
        description="Per question in play order: knew it, missed it, or null if "
        "never answered"
    )
    players: int = Field(description="Players who finished today, the player included")
    comparison: Optional[str] = Field(
        default=None,
        description="'Dnes nikto nehral pred tebou.', the rank (top half only) or 'Ťažká výzva.'",
    )
    rank: Optional[str] = Field(
        default=None, description="The rank line, only in the top half (for sharing)"
    )
    best_hit: Optional[DailyBestHit] = Field(
        default=None, description="The rarest question the player knew, shown last"
    )
    questions: Optional[List[DailyQuestionReview]] = Field(
        default=None,
        description="#251 the day's questions in play order with answers and "
        "explanations; only ever sent once the player has finished",
    )


class DailyChallengeState(BaseModel):
    date: str = Field(description="The player's local date, YYYY-MM-DD")
    language: str
    status: Literal["not_played", "in_progress", "played"]
    total: int = Field(description="Questions in the challenge")
    summary: Optional[DailySummary] = None
    bonus_offer: Optional[int] = Field(
        default=None,
        description="Extra questions for the rest of the day after finishing; "
        "null for subscribers or when the reward is off",
    )
    bonus_left: Optional[int] = Field(
        default=None,
        description="Null until today's challenge is finished, then the bonus "
        "questions still left (0 after midnight or when used up); null for subscribers",
    )
    days_played: int = Field(
        default=0, description="Finished daily challenges, all dates, never resets"
    )


class DailyCrewMember(BaseModel):
    """One row of the week's crew table (#239)."""

    member_id: Optional[str] = Field(
        default=None,
        description="Opaque id to remove this person; null on the player's own row",
    )
    name: Optional[str] = Field(
        default=None, description="Their name in the app; null on the player's own row"
    )
    points: int = Field(description="Rarity points from Monday to the given date")
    today: int = Field(description="Rarity points on the given date")
    days: int = Field(description="Days played this week")
    place: int = Field(default=0, description="1 = most points; equal points share it")
    is_you: bool = False


class DailyCrew(BaseModel):
    """Everyone the player swapped a daily link with who is in this week (#239).
    Empty ``members`` = no crew yet (the app shows how one forms)."""

    week_start: str = Field(description="Monday of the week, YYYY-MM-DD")
    members: List[DailyCrewMember] = Field(
        description="Best first, the player included; empty when no crew"
    )
