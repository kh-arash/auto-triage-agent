from langgraph.graph import END, START, StateGraph

from app.agent.nodes import (
    classify_incident_node,
    collect_context_node,
    final_report_node,
    github_issue_draft_node,
    recommend_actions_node,
    root_cause_node,
    safety_guard_node,
)
from app.agent.state import AgentState


def build_incident_graph():
    graph = StateGraph(AgentState)

    graph.add_node("collect_context", collect_context_node)
    graph.add_node("classify_incident", classify_incident_node)
    graph.add_node("root_cause_analysis", root_cause_node)
    graph.add_node("recommend_actions", recommend_actions_node)
    graph.add_node("safety_guard", safety_guard_node)
    graph.add_node("github_issue_draft", github_issue_draft_node)
    graph.add_node("final_report", final_report_node)

    graph.add_edge(START, "collect_context")
    graph.add_edge("collect_context", "classify_incident")
    graph.add_edge("classify_incident", "root_cause_analysis")
    graph.add_edge("root_cause_analysis", "recommend_actions")
    graph.add_edge("recommend_actions", "safety_guard")
    graph.add_edge("safety_guard", "github_issue_draft")
    graph.add_edge("github_issue_draft", "final_report")
    graph.add_edge("final_report", END)

    return graph
