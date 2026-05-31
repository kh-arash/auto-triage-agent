from app.core.config import get_settings
from app.tools.base import IncidentToolProvider
from app.tools.local_provider import LocalIncidentToolProvider


def get_tool_provider() -> IncidentToolProvider:
    settings = get_settings()

    if settings.tool_provider == "local":
        return LocalIncidentToolProvider()

    raise ValueError(f"Unsupported tool provider: {settings.tool_provider}")
