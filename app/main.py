from contextlib import asynccontextmanager

from fastapi import FastAPI
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app.agent.graph import build_incident_graph
from app.api.routes import router
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger

configure_logging()
settings = get_settings()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("app_starting", app_name=settings.app_name, env=settings.app_env)

    async with AsyncSqliteSaver.from_conn_string(settings.langgraph_checkpoint_db) as checkpointer:
        app.state.incident_graph = build_incident_graph().compile(checkpointer=checkpointer)

        logger.info("app_started")
        yield

    logger.info("app_stopped")


app = FastAPI(
    title=settings.app_name,
    version="0.5.0",
    description="Production-style AI agent for incident triage",
    lifespan=lifespan,
)

app.include_router(router)
