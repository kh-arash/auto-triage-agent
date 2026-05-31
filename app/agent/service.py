from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.schemas import (
    ApprovalRequest,
    IncidentRequest,
    IncidentStatusResponse,
    PublicIncidentStatus,
    TriageResponse,
)
from app.core.logging import get_logger
from app.db.models import IncidentStatus
from app.db.repository import IncidentRepository
from app.integrations.github import GitHubIntegrationError, GitHubIssueClient

logger = get_logger(__name__)


def _to_public_status(status: IncidentStatus) -> PublicIncidentStatus:
    return PublicIncidentStatus(status.value)


class IncidentTriageService:
    def __init__(self, session: AsyncSession, graph, github_client: GitHubIssueClient | None = None):
        self.session = session
        self.repository = IncidentRepository(session)
        self.graph = graph
        self.github_client = github_client or GitHubIssueClient()

    async def triage(self, request: IncidentRequest) -> TriageResponse:
        run_id = str(uuid4())
        thread_id = run_id

        log = logger.bind(run_id=run_id, thread_id=thread_id)

        log.info(
            "triage_started",
            service_name=request.service_name,
            endpoint=request.endpoint,
        )

        await self.repository.create_incident(
            run_id=run_id,
            thread_id=thread_id,
            request=request,
        )

        try:
            result = await self.graph.ainvoke(
                {
                    "run_id": run_id,
                    "incident": request,
                },
                config={
                    "configurable": {
                        "thread_id": thread_id,
                    }
                },
            )

            report = result["final_report"]

            status = IncidentStatus.pending_approval if report.needs_human_approval else IncidentStatus.completed

            await self.repository.update_report(
                run_id=run_id,
                report=report,
                status=status,
            )

            log.info(
                "triage_completed",
                status=status.value,
                severity=report.severity,
                category=report.category,
                needs_human_approval=report.needs_human_approval,
            )

            return TriageResponse(
                run_id=run_id,
                status=PublicIncidentStatus(status.value),
                report=report,
            )

        except Exception as exc:
            log.exception("triage_failed", error=str(exc))

            await self.repository.update_status(
                run_id=run_id,
                status=IncidentStatus.failed,
                error_message=str(exc),
            )

            raise

    async def get_status(self, run_id: str) -> IncidentStatusResponse:
        record = await self.repository.get_by_run_id(run_id)

        if record is None:
            raise ValueError(f"Incident not found: {run_id}")

        report = await self.repository.load_report(run_id)

        return IncidentStatusResponse(
            run_id=record.run_id,
            status=_to_public_status(record.status),
            report=report,
            error_message=record.error_message,
        )

    async def approve(
        self,
        run_id: str,
        approval: ApprovalRequest,
    ) -> IncidentStatusResponse:
        record = await self.repository.get_by_run_id(run_id)

        if record is None:
            raise ValueError(f"Incident not found: {run_id}")

        if record.status != IncidentStatus.pending_approval:
            raise ValueError(f"Incident is not pending approval. Current status: {record.status.value}")

        if not approval.approved:
            await self.repository.update_status(
                run_id=run_id,
                status=IncidentStatus.rejected,
                error_message=approval.reason,
            )
            return await self.get_status(run_id)

        report = await self.repository.load_report(run_id)

        if report is None:
            raise ValueError(f"Incident report not found for run_id: {run_id}")

        if report.github_issue_draft is None:
            raise ValueError("GitHub issue draft not found in incident report.")

        log = logger.bind(run_id=run_id)

        execution = await self.repository.create_action_execution(
            run_id=run_id,
            action_type="github_issue_creation",
            request_payload={
                "title": report.github_issue_draft.title,
                "labels": report.github_issue_draft.labels,
            },
        )

        try:
            issue_result = await self.github_client.create_issue(
                run_id=run_id,
                draft=report.github_issue_draft,
            )

            await self.repository.mark_action_succeeded(
                execution_id=execution.id,
                result_payload={
                    "issue_number": issue_result.issue_number,
                    "html_url": issue_result.html_url,
                },
            )

            updated_report = report.model_copy(
                update={
                    "github_issue_result": issue_result,
                }
            )

            await self.repository.update_github_issue(
                run_id=run_id,
                issue_url=issue_result.html_url,
                issue_number=issue_result.issue_number,
                report_json=updated_report.model_dump_json(),
            )

            await self.repository.update_status(
                run_id=run_id,
                status=IncidentStatus.approved,
            )

            log.info(
                "incident_approved_and_github_issue_created",
                github_issue_url=issue_result.html_url,
                github_issue_number=issue_result.issue_number,
            )

            return await self.get_status(run_id)

        except GitHubIntegrationError as exc:
            log.exception("github_issue_creation_failed", error=str(exc))

            await self.repository.mark_action_failed(
                execution_id=execution.id,
                error_message=str(exc),
            )

            await self.repository.update_status(
                run_id=run_id,
                status=IncidentStatus.failed,
                error_message=str(exc),
            )
            raise ValueError(str(exc)) from exc
