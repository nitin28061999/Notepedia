
from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.document import Document
    from app.db.models.user import UserProfile
    from app.db.models.workspace_member import WorkspaceMember


class Workspace(Base):
    """Personal or collaborative knowledge workspace."""

    __tablename__ = "workspaces"

    __table_args__ = (
        CheckConstraint(
            "workspace_type IN ('personal', 'team')",
            name="workspace_type_allowed",
        ),
        Index(
            "uq_workspaces_one_personal_per_owner",
            "owner_user_id",
            unique=True,
            postgresql_where=text("workspace_type = 'personal'"),
            sqlite_where=text("workspace_type = 'personal'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    workspace_type: Mapped[str] = mapped_column(
        String(20),
        default="personal",
        server_default="personal",
        nullable=False,
    )

    owner_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("user_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    owner: Mapped["UserProfile"] = relationship(
        back_populates="owned_workspaces",
        foreign_keys=[owner_user_id],
    )

    memberships: Mapped[list["WorkspaceMember"]] = relationship(
        back_populates="workspace",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    documents: Mapped[list["Document"]] = relationship(
        back_populates="workspace",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
