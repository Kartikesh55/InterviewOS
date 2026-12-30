from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.models.interview import Difficulty
from app.services.analytics import performance_summary
from app.schemas.interview import (
    PerformanceSummary,
    CreateInterviewRequest,
    InterviewDetailsResponse,
    InterviewResponse,
    InterviewPage,
)
from app.services import interview_service


router = APIRouter(prefix="/api/interviews", tags=["interviews"])
DbSession = Annotated[Session, Depends(get_db_session)]


@router.get("", response_model=InterviewPage)
def list_interviews(
    session: DbSession,
    offset: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
):
    return interview_service.list_interviews(session, offset, limit)


@router.post("", response_model=InterviewResponse, status_code=status.HTTP_201_CREATED)
def create_interview(request: CreateInterviewRequest, session: DbSession):
    return interview_service.create_interview(session, request)


@router.get("/analytics", response_model=PerformanceSummary)
def analytics(session: DbSession, difficulty: Difficulty | None = None):
    return performance_summary(session, difficulty)


@router.get("/{interview_id}", response_model=InterviewDetailsResponse)
def get_interview(interview_id: UUID, session: DbSession):
    return interview_service.get_interview_details(session, interview_id)


@router.post("/{interview_id}/start", response_model=InterviewResponse)
def start_interview(interview_id: UUID, session: DbSession):
    return interview_service.start_interview(session, interview_id)


@router.post("/{interview_id}/complete", response_model=InterviewResponse)
def complete_interview(interview_id: UUID, session: DbSession):
    return interview_service.complete_interview(session, interview_id)
