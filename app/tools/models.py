from pydantic import BaseModel


class LogSearchResult(BaseModel):
    source: str
    message: str
    request_id: str | None = None
    timestamp: str | None = None


class DeploymentResult(BaseModel):
    service_name: str
    version: str
    description: str
    deployed_at: str | None = None


class EndpointMetrics(BaseModel):
    endpoint: str | None
    p95_latency_ms: float
    error_rate_percent: float
    requests_per_minute: int
