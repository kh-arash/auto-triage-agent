import time

from app.agent.prompts import (
    ACTION_PROMPT,
    CLASSIFICATION_PROMPT,
    GITHUB_ISSUE_DRAFT_PROMPT,
    ROOT_CAUSE_PROMPT,
)
from app.agent.schemas import (
    ActionPlan,
    GitHubIssueDraft,
    IncidentClassification,
    IncidentReport,
    RootCauseAnalysis,
)
from app.agent.state import AgentState
from app.core.llm import get_chat_model
from app.core.logging import get_logger
from app.tools import get_tool_provider

logger = get_logger(__name__)


def _serialize_for_llm(value):
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if isinstance(value, list):
        return [_serialize_for_llm(item) for item in value]
    if isinstance(value, dict):
        return {key: _serialize_for_llm(item) for key, item in value.items()}
    return value


async def collect_context_node(state: AgentState) -> AgentState:
    started_at = time.perf_counter()
    run_id = state["run_id"]
    incident = state["incident"]

    log = logger.bind(run_id=run_id, node="collect_context")
    log.info(
        "node_started",
        service_name=incident.service_name,
        endpoint=incident.endpoint,
    )

    provider = get_tool_provider()

    related_logs = await provider.search_logs(
        service_name=incident.service_name,
        endpoint=incident.endpoint,
        raw_logs=incident.logs,
    )
    recent_deployments = await provider.search_recent_deployments(
        service_name=incident.service_name,
    )
    endpoint_metrics = await provider.get_endpoint_metrics(
        endpoint=incident.endpoint,
    )

    latency_ms = round((time.perf_counter() - started_at) * 1000, 2)

    log.info(
        "node_completed",
        latency_ms=latency_ms,
        logs_found=len(related_logs),
        deployments_found=len(recent_deployments),
        error_rate_percent=endpoint_metrics.error_rate_percent,
    )

    return {
        "related_logs": related_logs,
        "recent_deployments": recent_deployments,
        "endpoint_metrics": endpoint_metrics,
    }


async def classify_incident_node(state: AgentState) -> AgentState:
    started_at = time.perf_counter()
    run_id = state["run_id"]
    log = logger.bind(run_id=run_id, node="classify_incident")

    log.info("node_started")

    llm = get_chat_model().with_structured_output(IncidentClassification)

    payload = {
        "incident": _serialize_for_llm(state["incident"]),
        "logs": _serialize_for_llm(state.get("related_logs", [])),
        "recent_deployments": _serialize_for_llm(state.get("recent_deployments", [])),
        "endpoint_metrics": _serialize_for_llm(state.get("endpoint_metrics")),
    }

    classification = await llm.ainvoke(
        [
            ("system", CLASSIFICATION_PROMPT),
            ("user", str(payload)),
        ]
    )

    latency_ms = round((time.perf_counter() - started_at) * 1000, 2)

    log.info(
        "node_completed",
        latency_ms=latency_ms,
        severity=classification.severity,
        category=classification.category,
        confidence=classification.confidence,
    )

    return {
        "classification": classification,
    }


async def root_cause_node(state: AgentState) -> AgentState:
    started_at = time.perf_counter()
    run_id = state["run_id"]
    log = logger.bind(run_id=run_id, node="root_cause_analysis")

    log.info("node_started")

    llm = get_chat_model().with_structured_output(RootCauseAnalysis)

    payload = {
        "incident": _serialize_for_llm(state["incident"]),
        "classification": _serialize_for_llm(state["classification"]),
        "logs": _serialize_for_llm(state.get("related_logs", [])),
        "recent_deployments": _serialize_for_llm(state.get("recent_deployments", [])),
        "endpoint_metrics": _serialize_for_llm(state.get("endpoint_metrics")),
    }

    analysis = await llm.ainvoke(
        [
            ("system", ROOT_CAUSE_PROMPT),
            ("user", str(payload)),
        ]
    )

    latency_ms = round((time.perf_counter() - started_at) * 1000, 2)

    log.info(
        "node_completed",
        latency_ms=latency_ms,
        probable_causes_count=len(analysis.probable_causes),
        missing_information_count=len(analysis.missing_information),
    )

    return {
        "root_cause_analysis": analysis,
    }


async def recommend_actions_node(state: AgentState) -> AgentState:
    started_at = time.perf_counter()
    run_id = state["run_id"]
    log = logger.bind(run_id=run_id, node="recommend_actions")

    log.info("node_started")

    llm = get_chat_model().with_structured_output(ActionPlan)

    payload = {
        "incident": _serialize_for_llm(state["incident"]),
        "classification": _serialize_for_llm(state["classification"]),
        "root_cause_analysis": _serialize_for_llm(state["root_cause_analysis"]),
        "logs": _serialize_for_llm(state.get("related_logs", [])),
        "endpoint_metrics": _serialize_for_llm(state.get("endpoint_metrics")),
    }

    action_plan = await llm.ainvoke(
        [
            ("system", ACTION_PROMPT),
            ("user", str(payload)),
        ]
    )

    needs_approval = any(action.requires_approval for action in action_plan.actions)

    latency_ms = round((time.perf_counter() - started_at) * 1000, 2)

    log.info(
        "node_completed",
        latency_ms=latency_ms,
        actions_count=len(action_plan.actions),
        needs_human_approval=needs_approval,
    )

    return {
        "recommended_actions": action_plan.actions,
        "needs_human_approval": needs_approval,
    }


async def safety_guard_node(state: AgentState) -> AgentState:
    started_at = time.perf_counter()
    run_id = state["run_id"]
    log = logger.bind(run_id=run_id, node="safety_guard")

    log.info("node_started")

    risky_keywords = [
        "delete",
        "drop",
        "truncate",
        "restart production",
        "deploy",
        "migration",
        "change auth",
        "rotate secret",
        "modify database",
        "disable",
    ]

    actions = state.get("recommended_actions", [])
    needs_approval = state.get("needs_human_approval", False)
    changed_actions = 0

    for action in actions:
        text = f"{action.action} {action.reason}".lower()

        if any(keyword in text for keyword in risky_keywords):
            if not action.requires_approval:
                changed_actions += 1
            action.requires_approval = True
            needs_approval = True

    latency_ms = round((time.perf_counter() - started_at) * 1000, 2)

    log.info(
        "node_completed",
        latency_ms=latency_ms,
        changed_actions=changed_actions,
        needs_human_approval=needs_approval,
    )

    return {
        "recommended_actions": actions,
        "needs_human_approval": needs_approval,
    }


async def final_report_node(state: AgentState) -> AgentState:
    started_at = time.perf_counter()
    run_id = state["run_id"]
    log = logger.bind(run_id=run_id, node="final_report")

    log.info("node_started")

    incident = state["incident"]
    classification = state["classification"]
    analysis = state["root_cause_analysis"]
    actions = state["recommended_actions"]
    github_issue_draft = state.get("github_issue_draft")
    github_issue_result = state.get("github_issue_result")

    if state["needs_human_approval"]:
        final_recommendation = "Some recommended actions require human approval before execution."
    else:
        final_recommendation = "All recommended actions are investigation-focused and low risk."

    report = IncidentReport(
        run_id=run_id,
        title=incident.title,
        severity=classification.severity,
        category=classification.category,
        summary=classification.short_summary,
        probable_causes=analysis.probable_causes,
        evidence=analysis.evidence,
        recommended_actions=actions,
        needs_human_approval=state["needs_human_approval"],
        final_recommendation=final_recommendation,
        github_issue_draft=github_issue_draft,
        github_issue_result=github_issue_result,
    )

    latency_ms = round((time.perf_counter() - started_at) * 1000, 2)

    log.info(
        "node_completed",
        latency_ms=latency_ms,
        severity=report.severity,
        category=report.category,
        needs_human_approval=report.needs_human_approval,
    )

    return {
        "final_report": report,
    }


async def github_issue_draft_node(state: AgentState) -> AgentState:
    started_at = time.perf_counter()
    run_id = state["run_id"]
    log = logger.bind(run_id=run_id, node="github_issue_draft")

    log.info("node_started")

    llm = get_chat_model().with_structured_output(GitHubIssueDraft)

    payload = {
        "incident": _serialize_for_llm(state["incident"]),
        "classification": _serialize_for_llm(state["classification"]),
        "root_cause_analysis": _serialize_for_llm(state["root_cause_analysis"]),
        "recommended_actions": _serialize_for_llm(state["recommended_actions"]),
        "needs_human_approval": state["needs_human_approval"],
    }

    draft = await llm.ainvoke(
        [
            ("system", GITHUB_ISSUE_DRAFT_PROMPT),
            ("user", str(payload)),
        ]
    )

    latency_ms = round((time.perf_counter() - started_at) * 1000, 2)

    log.info(
        "node_completed",
        latency_ms=latency_ms,
        title=draft.title,
        labels=draft.labels,
    )

    return {
        "github_issue_draft": draft,
    }
