from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.schemas import (
    ApprovalRequest,
    IncidentRequest,
    IncidentStatusResponse,
    TriageResponse,
)
from app.agent.service import IncidentTriageService
from app.db.session import get_db_session

router = APIRouter()


def get_service(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> IncidentTriageService:
    return IncidentTriageService(
        session=session,
        graph=request.app.state.incident_graph,
    )


ServiceDep = Annotated[IncidentTriageService, Depends(get_service)]


@router.post("/triage", response_model=TriageResponse)
async def triage_incident(
    request: IncidentRequest,
    service: ServiceDep,
):
    try:
        return await service.triage(request)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/incidents/{run_id}", response_model=IncidentStatusResponse)
async def get_incident_status(
    run_id: str,
    service: ServiceDep,
):
    try:
        return await service.get_status(run_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/incidents/{run_id}/approval", response_model=IncidentStatusResponse)
async def approve_incident(
    run_id: str,
    approval: ApprovalRequest,
    service: ServiceDep,
):
    try:
        return await service.approve(run_id, approval)
    except ValueError as exc:
        message = str(exc)

        if "not found" in message.lower():
            raise HTTPException(status_code=404, detail=message) from exc

        raise HTTPException(status_code=400, detail=message) from exc


@router.get("/health")
async def health_check():
    return {"status": "ok"}
