from abc import ABC, abstractmethod

from app.tools.models import DeploymentResult, EndpointMetrics, LogSearchResult


class IncidentToolProvider(ABC):
    @abstractmethod
    async def search_logs(
        self,
        service_name: str,
        endpoint: str | None,
        raw_logs: str | None,
    ) -> list[LogSearchResult]:
        raise NotImplementedError

    @abstractmethod
    async def search_recent_deployments(
        self,
        service_name: str,
    ) -> list[DeploymentResult]:
        raise NotImplementedError

    @abstractmethod
    async def get_endpoint_metrics(
        self,
        endpoint: str | None,
    ) -> EndpointMetrics:
        raise NotImplementedError
