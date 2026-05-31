from enum import Enum

from pydantic import BaseModel, Field


class GitHubIssueDraft(BaseModel):
    title: str
    body: str
    labels: list[str] = []


class GitHubIssueResult(BaseModel):
    issue_number: int
    issue_url: str
    html_url: str


class Severity(Enum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class IncidentCategory(Enum):
    database = "database"
    authentication = "authentication"
    validation = "validation"
    external_api = "external_api"
    performance = "performance"
    infrastructure = "infrastructure"
    unknown = "unknown"


class IncidentRequest(BaseModel):
    title: str
    description: str
    logs: str | None = None
    service_name: str = "unknown-service"
    endpoint: str | None = None


class IncidentClassification(BaseModel):
    severity: Severity
    category: IncidentCategory
    short_summary: str
    confidence: float = Field(ge=0, le=1)


class RootCauseAnalysis(BaseModel):
    probable_causes: list[str]
    evidence: list[str]
    missing_information: list[str]


class RecommendedAction(BaseModel):
    action: str
    reason: str
    risk_level: Severity
    requires_approval: bool


class ActionPlan(BaseModel):
    actions: list[RecommendedAction]


class IncidentReport(BaseModel):
    run_id: str
    title: str
    severity: Severity
    category: IncidentCategory
    summary: str
    probable_causes: list[str]
    evidence: list[str]
    recommended_actions: list[RecommendedAction]
    needs_human_approval: bool
    final_recommendation: str
    github_issue_draft: GitHubIssueDraft | None = None
    github_issue_result: GitHubIssueResult | None = None


class PublicIncidentStatus(Enum):
    running = "running"
    completed = "completed"
    pending_approval = "pending_approval"
    approved = "approved"
    rejected = "rejected"
    failed = "failed"


class TriageResponse(BaseModel):
    run_id: str
    status: PublicIncidentStatus
    report: IncidentReport | None = None


class ApprovalRequest(BaseModel):
    approved: bool
    reviewer: str | None = None
    reason: str | None = None


class IncidentStatusResponse(BaseModel):
    run_id: str
    status: PublicIncidentStatus
    report: IncidentReport | None = None
    error_message: str | None = None
