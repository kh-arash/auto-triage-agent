from app.tools.base import IncidentToolProvider
from app.tools.models import DeploymentResult, EndpointMetrics, LogSearchResult


class LocalIncidentToolProvider(IncidentToolProvider):
    async def search_logs(
        self,
        service_name: str,
        endpoint: str | None,
        raw_logs: str | None,
    ) -> list[LogSearchResult]:
        results: list[LogSearchResult] = []

        if raw_logs:
            results.append(
                LogSearchResult(
                    source="user_input",
                    message=raw_logs,
                    request_id="from-user-log",
                )
            )

        if endpoint == "/api/orders":
            results.append(
                LogSearchResult(
                    source="local_demo_logs",
                    message="ERROR database timeout after 30000ms endpoint=/api/orders request_id=abc-123",
                    request_id="abc-123",
                    timestamp="2026-05-31T10:15:00Z",
                )
            )

        return results or [
            LogSearchResult(
                source="local_demo_logs",
                message=f"No related logs found for service={service_name}",
            )
        ]

    async def search_recent_deployments(
        self,
        service_name: str,
    ) -> list[DeploymentResult]:
        if service_name == "order-service":
            return [
                DeploymentResult(
                    service_name="order-service",
                    version="v1.8.3",
                    description="Changed order repository query and added new filtering logic",
                    deployed_at="2026-05-30T14:20:00Z",
                )
            ]

        return []

    async def get_endpoint_metrics(
        self,
        endpoint: str | None,
    ) -> EndpointMetrics:
        if endpoint == "/api/orders":
            return EndpointMetrics(
                endpoint=endpoint,
                p95_latency_ms=4200,
                error_rate_percent=12.5,
                requests_per_minute=850,
            )

        return EndpointMetrics(
            endpoint=endpoint,
            p95_latency_ms=250,
            error_rate_percent=0.2,
            requests_per_minute=100,
        )
