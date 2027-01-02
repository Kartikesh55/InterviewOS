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
            difficulty=problem.difficulty, number_of_questions=2,
            status=InterviewStatus.IN_PROGRESS, current_question_order=1,
        )
        for index, (prompt, rubric) in enumerate([
            (problem.prompt, ["Algorithm correctness and test evidence", "Boundary cases",
                              "Time complexity justification", "Auxiliary space complexity justification"]),
            (problem.discussion, ["Reasoning and correctness", "Implementation trade-offs"]),
        ], start=1):
            interview.questions.append(InterviewQuestion(
                question_text=prompt, question_order=index, source=QuestionSource.GENERATED,
                criteria=[QuestionCriterion(criterion_order=i, criterion=c) for i, c in enumerate(rubric)],
            ))
        session.add(interview)
        session.flush()
        return interview_response(interview)
