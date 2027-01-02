"""Versioned practice problems. Only numeric results cross the execution boundary."""


from sqlalchemy.orm import Session

from app.core.exceptions import ResourceNotFound
from app.models.interview import (
    Interview, InterviewQuestion, InterviewStatus, QuestionCriterion, QuestionSource,
)
from app.services.mapping import interview_response
from app.services.problems import problem_for


def start_coding(session: Session, key: str):
    problem = problem_for(key)
    with session.begin():
        interview = Interview(
            target_role=f"Live coding · {problem.title}",
            difficulty=problem.difficulty, number_of_questions=1,
            status=InterviewStatus.IN_PROGRESS, current_question_order=1,
        )
        interview.questions.append(InterviewQuestion(
            question_text=problem.prompt, question_order=1, source=QuestionSource.GENERATED,
            criteria=[QuestionCriterion(criterion_order=0, criterion="Pass all test cases")],
        ))
        session.add(interview)
        session.flush()
        return interview_response(interview)
