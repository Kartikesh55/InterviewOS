from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StrictInt
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.schemas.interview import InterviewResponse
from app.services.coding import start_coding
from app.services.problems import PROBLEMS, problem_for

router = APIRouter(prefix="/api/coding", tags=["coding"])


@router.get("")
def catalog():
    return [
        dict(key=key, title=p.title, difficulty=p.difficulty, prompt=p.prompt,
             examples=p.examples, hints=p.hints, hiddenCount=len(p.checks))
        for key, p in PROBLEMS.items()
    ]


@router.post("/{key}/start", response_model=InterviewResponse, status_code=201)
def start(key: str, session: Annotated[Session, Depends(get_db_session)]):
    return start_coding(session, key)


@router.get("/{key}/inputs")
def inputs(key: str):
    return [values for values, _ in problem_for(key).checks]


class Results(BaseModel):
    outputs: list[StrictInt | None] = Field(max_length=100)


@router.post("/{key}/check")
def check(key: str, request: Results):
    checks = problem_for(key).checks
    return {"passed": sum(value == expected for value, (_, expected)
                          in zip(request.outputs, checks)) if len(request.outputs) == len(checks) else 0}
