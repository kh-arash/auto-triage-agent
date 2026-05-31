import pytest

from app.agent.schemas import (
    ApprovalRequest,
    GitHubIssueDraft,
    IncidentCategory,
    IncidentReport,
    IncidentRequest,
    PublicIncidentStatus,
    RecommendedAction,
    Severity,
)
from app.agent.service import IncidentTriageService
from app.db.models import IncidentStatus
from app.db.repository import IncidentRepository
from tests.fakes import FakeGitHubIssueClient


class FakeGraph:
    async def ainvoke(self, *args, **kwargs):
        raise NotImplementedError


@pytest.mark.asyncio
async def test_approval_creates_github_issue(db_session):
    repository = IncidentRepository(db_session)

    run_id = "test-run-id"
    thread_id = run_id

    request = IncidentRequest(
        title="500 errors on /api/orders",
        description="Database timeout",
        logs="ERROR database timeout",
        service_name="order-service",
        endpoint="/api/orders",
    )

    await repository.create_incident(
        run_id=run_id,
        thread_id=thread_id,
        request=request,
    )

    report = IncidentReport(
        run_id=run_id,
        title=request.title,
        severity=Severity.high,
        category=IncidentCategory.database,
        summary="Database timeout on /api/orders",
        probable_causes=["Slow query"],
        evidence=["database timeout"],
        recommended_actions=[
            RecommendedAction(
                action="Create GitHub issue",
                reason="Needs follow-up",
                risk_level=Severity.medium,
                requires_approval=True,
            )
        ],
        needs_human_approval=True,
        final_recommendation="Requires approval",
        github_issue_draft=GitHubIssueDraft(
            title="500 errors on /api/orders",
            body="## Summary\nDatabase timeout",
            labels=["incident", "ai-triage"],
        ),
    )

    await repository.update_report(
        run_id=run_id,
        report=report,
        status=IncidentStatus.pending_approval,
    )

    fake_github_client = FakeGitHubIssueClient()

    service = IncidentTriageService(
        session=db_session,
        graph=FakeGraph(),
        github_client=fake_github_client,
    )

    response = await service.approve(
        run_id=run_id,
        approval=ApprovalRequest(
            approved=True,
            reviewer="Arash",
            reason="Approved",
        ),
    )

    assert response.status == PublicIncidentStatus.approved
    assert response.report is not None
    assert response.report.github_issue_result is not None
    assert response.report.github_issue_result.html_url == "https://github.com/test/test/issues/1"
    assert len(fake_github_client.created_issues) == 1
