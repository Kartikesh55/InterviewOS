from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.interview import (
    AnswerMissingConcept, Difficulty, EvaluationStatus, Interview,
    InterviewAnswer, InterviewQuestion, InterviewStatus,
)
from app.schemas.interview import PerformanceSummary, PracticeTopic, SessionScore


def _mean(values):
    scores = [Decimal(str(value)) for value in values if value is not None]
    if not scores:
        return None
    return float((sum(scores) / len(scores)).quantize(Decimal("0.01"), ROUND_HALF_UP))


def performance_summary(session: Session, difficulty: Difficulty | None):
    # Limit interviews before joining concepts so a long rubric cannot skew scores.
    scored = (
        select(Interview.id)
        .join(InterviewQuestion, InterviewQuestion.interview_id == Interview.id)
        .join(InterviewAnswer, InterviewAnswer.interview_question_id == InterviewQuestion.id)
        .where(
            Interview.status == InterviewStatus.COMPLETED,
            InterviewAnswer.evaluation_status == EvaluationStatus.COMPLETED,
            InterviewAnswer.overall_score.is_not(None),
        )
    )
    if difficulty is not None:
        scored = scored.where(Interview.difficulty == difficulty)
    order = (Interview.created_at.desc(), Interview.id.desc())
    recent = scored.group_by(Interview.id, Interview.created_at).order_by(*order).limit(10)
    query = (
        scored.add_columns(
            Interview.target_role, Interview.difficulty, Interview.created_at,
            InterviewAnswer.id.label("answer_id"), InterviewAnswer.overall_score,
            InterviewAnswer.technical_accuracy, InterviewAnswer.completeness,
            InterviewAnswer.clarity, InterviewAnswer.depth, AnswerMissingConcept.concept,
        )
        .outerjoin(AnswerMissingConcept, AnswerMissingConcept.answer_id == InterviewAnswer.id)
        .where(Interview.id.in_(recent))
        .order_by(*order, InterviewQuestion.question_order, AnswerMissingConcept.concept_order)
    )
    answers = {}
    grouped = {}
    topics: dict[str, PracticeTopic] = {}
    seen: set[tuple[UUID, str]] = set()
    for row in session.execute(query):
        if row.answer_id not in answers:
            answers[row.answer_id] = row
            grouped.setdefault(row.id, []).append(row)
        concept = " ".join((row.concept or "").split())
        key = concept.casefold()
        if key and (row.id, key) not in seen:
            seen.add((row.id, key))
            if key not in topics:
                topics[key] = PracticeTopic(concept=concept, sessions=0, interview_id=row.id)
            topics[key].sessions += 1

    sessions = [
        SessionScore(
            id=interview_id, target_role=rows[0].target_role,
            created_at=rows[0].created_at, difficulty=rows[0].difficulty,
            score=_mean(r.overall_score for r in rows), answers=len(rows),
        )
        for interview_id, rows in grouped.items()
    ]
    return PerformanceSummary(
        sessions=sessions,
        average=_mean(r.overall_score for r in answers.values()),
        technical_accuracy=_mean(r.technical_accuracy for r in answers.values()),
        completeness=_mean(r.completeness for r in answers.values()),
        clarity=_mean(r.clarity for r in answers.values()),
        depth=_mean(r.depth for r in answers.values()),
        topics=sorted(topics.values(), key=lambda t: -t.sessions)[:5],
    )
