import pytest

from app.agent.nodes import safety_guard_node
from app.agent.schemas import RecommendedAction, Severity


@pytest.mark.asyncio
async def test_safety_guard_requires_approval_for_risky_action():
    state = {
        "run_id": "test-run-id",
        "recommended_actions": [
            RecommendedAction(
                action="Restart production service",
                reason="Service may be stuck",
                risk_level=Severity.high,
                requires_approval=False,
            )
        ],
        "needs_human_approval": False,
    }

    result = await safety_guard_node(state)

    assert result["needs_human_approval"] is True
    assert result["recommended_actions"][0].requires_approval is True
