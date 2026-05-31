import enum
from datetime import UTC, datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class IncidentStatus(enum.Enum):
    running = "running"
    completed = "completed"
    pending_approval = "pending_approval"
    approved = "approved"
    rejected = "rejected"
    failed = "failed"


class IncidentRecord(Base):
    __tablename__ = "incidents"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    thread_id: Mapped[str] = mapped_column(String(64), index=True)

    title: Mapped[str] = mapped_column(String(500))
    service_name: Mapped[str] = mapped_column(String(200))
    endpoint: Mapped[str | None] = mapped_column(String(300), nullable=True)

    status: Mapped[IncidentStatus] = mapped_column(
        SQLEnum(
            IncidentStatus,
            name="incident_status",
            values_callable=lambda enum_cls: [item.value for item in enum_cls],
        ),
        default=IncidentStatus.running,
        nullable=False,
        index=True,
    )

    request_json: Mapped[str] = mapped_column(Text, nullable=False)
    report_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
    github_issue_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    github_issue_number: Mapped[int | None] = mapped_column(Integer, nullable=True)


class ActionExecutionStatus(enum.Enum):
    pending = "pending"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"
    skipped = "skipped"


class IncidentActionExecution(Base):
    __tablename__ = "incident_action_executions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)

    run_id: Mapped[str] = mapped_column(String(64), index=True)
    action_type: Mapped[str] = mapped_column(String(100))

    status: Mapped[ActionExecutionStatus] = mapped_column(
        SQLEnum(
            ActionExecutionStatus,
            name="action_execution_status",
            values_callable=lambda enum_cls: [item.value for item in enum_cls],
        ),
        default=ActionExecutionStatus.pending,
        nullable=False,
        index=True,
    )

    request_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
