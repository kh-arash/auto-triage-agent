from typing import TypedDict

from app.agent.schemas import (
    GitHubIssueDraft,
    GitHubIssueResult,
    IncidentClassification,
    IncidentReport,
    IncidentRequest,
    RecommendedAction,
    RootCauseAnalysis,
)
from app.tools.models import DeploymentResult, EndpointMetrics, LogSearchResult


class AgentState(TypedDict, total=False):
    run_id: str
    incident: IncidentRequest

    related_logs: list[LogSearchResult]
    recent_deployments: list[DeploymentResult]
    endpoint_metrics: EndpointMetrics

    classification: IncidentClassification
    root_cause_analysis: RootCauseAnalysis
    recommended_actions: list[RecommendedAction]

    needs_human_approval: bool
    final_report: IncidentReport

    github_issue_draft: GitHubIssueDraft
    github_issue_result: GitHubIssueResult
