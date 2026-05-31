import json
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.schemas import IncidentReport, IncidentRequest
from app.db.models import ActionExecutionStatus, IncidentActionExecution, IncidentRecord, IncidentStatus


class IncidentRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_incident(
        self,
        *,
        run_id: str,
        thread_id: str,
        request: IncidentRequest,
    ) -> IncidentRecord:
        record = IncidentRecord(
            run_id=run_id,
            thread_id=thread_id,
            title=request.title,
            service_name=request.service_name,
            endpoint=request.endpoint,
            status=IncidentStatus.running,
            request_json=request.model_dump_json(),
        )

        self.session.add(record)
        await self.session.commit()
        await self.session.refresh(record)

        return record

    async def get_by_run_id(self, run_id: str) -> IncidentRecord | None:
        result = await self.session.execute(select(IncidentRecord).where(IncidentRecord.run_id == run_id))
        return result.scalar_one_or_none()

    async def update_report(
        self,
        *,
        run_id: str,
        report: IncidentReport,
        status: IncidentStatus,
    ) -> None:
        record = await self.get_by_run_id(run_id)
        if record is None:
            raise ValueError(f"Incident not found: {run_id}")

        record.report_json = report.model_dump_json()
        record.status = status

        await self.session.commit()

    async def update_status(
        self,
        *,
        run_id: str,
        status: IncidentStatus,
        error_message: str | None = None,
    ) -> None:
        record = await self.get_by_run_id(run_id)
        if record is None:
            raise ValueError(f"Incident not found: {run_id}")

        record.status = status
        record.error_message = error_message

        await self.session.commit()

    async def load_report(self, run_id: str) -> IncidentReport | None:
        record = await self.get_by_run_id(run_id)

        if record is None or record.report_json is None:
            return None

        return IncidentReport.model_validate(json.loads(record.report_json))

    async def update_github_issue(
        self,
        *,
        run_id: str,
        issue_url: str,
        issue_number: int,
        report_json: str | None = None,
    ) -> None:
        record = await self.get_by_run_id(run_id)
        if record is None:
            raise ValueError(f"Incident not found: {run_id}")

        record.github_issue_url = issue_url
        record.github_issue_number = issue_number

        if report_json is not None:
            record.report_json = report_json

        await self.session.commit()

    async def create_action_execution(
        self,
        *,
        run_id: str,
        action_type: str,
        request_payload: dict | None = None,
    ) -> IncidentActionExecution:
        execution = IncidentActionExecution(
            run_id=run_id,
            action_type=action_type,
            status=ActionExecutionStatus.running,
            request_json=json.dumps(request_payload or {}),
        )

        self.session.add(execution)
        await self.session.commit()
        await self.session.refresh(execution)

        return execution

    async def mark_action_succeeded(
        self,
        *,
        execution_id: int,
        result_payload: dict | None = None,
    ) -> None:
        execution = await self.session.get(IncidentActionExecution, execution_id)

        if execution is None:
            raise ValueError(f"Action execution not found: {execution_id}")

        execution.status = ActionExecutionStatus.succeeded
        execution.result_json = json.dumps(result_payload or {})
        execution.completed_at = datetime.now(UTC)

        await self.session.commit()

    async def mark_action_failed(
        self,
        *,
        execution_id: int,
        error_message: str,
    ) -> None:
        execution = await self.session.get(IncidentActionExecution, execution_id)

        if execution is None:
            raise ValueError(f"Action execution not found: {execution_id}")

        execution.status = ActionExecutionStatus.failed
        execution.error_message = error_message
        execution.completed_at = datetime.now(UTC)

        await self.session.commit()
