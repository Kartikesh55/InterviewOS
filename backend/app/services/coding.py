"""Build and persist progressive coding rounds before the first submission."""
from random import choice

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.interview import (
    Difficulty, Interview, InterviewQuestion, InterviewStatus, QuestionCriterion, QuestionSource,
)
from app.services.mapping import interview_response
from app.services.problems import PROBLEMS, problem_for

ROUND_TITLE = "Live coding - progressive round"
LEVELS = (Difficulty.BEGINNER, Difficulty.INTERMEDIATE, Difficulty.ADVANCED)


def _draw(session):
    recent = session.scalars(
        select(Interview).where(Interview.target_role == ROUND_TITLE)
        .order_by(Interview.created_at.desc()).limit(2)
    )
    seen = {q.question_text for interview in recent for q in interview.questions}
    for level in LEVELS:
        pool = [p for p in PROBLEMS.values() if p.difficulty == level]
        yield choice([p for p in pool if p.prompt not in seen] or pool)


def start_coding(session: Session, key: str | None = None):
    with session.begin():
        problems = [problem_for(key)] if key else list(_draw(session))
        interview = Interview(
            target_role=f"Live coding \u00b7 {problems[0].title}" if key else ROUND_TITLE,
            difficulty=problems[0].difficulty if key else Difficulty.INTERMEDIATE,
            number_of_questions=len(problems),
            status=InterviewStatus.IN_PROGRESS, current_question_order=1,
        )
        for order, problem in enumerate(problems, 1):
            interview.questions.append(InterviewQuestion(
                question_text=problem.prompt, question_order=order, source=QuestionSource.GENERATED,
                criteria=[QuestionCriterion(criterion_order=0, criterion="Pass all test cases")],
            ))
        session.add(interview)
        session.flush()
        return interview_response(interview)
