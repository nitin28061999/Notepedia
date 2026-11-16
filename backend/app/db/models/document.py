from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

if TYPE_CHECKING:
    from app.db.models.user import UserProfile
    from app.db.models.workspace import Workspace
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base


class Document(Base):
    """Uploaded document metadata and ingestion state."""

    __tablename__ = "documents"

    __table_args__ = (
        CheckConstraint(
            "processing_status IN "
            "('uploaded', 'processing', 'ready', 'failed')",
            name="document_status_allowed",
        ),
        CheckConstraint(
            "size_bytes >= 0",
            name="document_size_nonnegative",
        ),
        Index(
            "ix_documents_workspace_status",
            "workspace_id",
            "processing_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    workspace_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )

    uploaded_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("user_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    original_filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    storage_key: Mapped[str] = mapped_column(
        String(512),
        unique=True,
        nullable=False,
    )

    mime_type: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    size_bytes: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    processing_status: Mapped[str] = mapped_column(
        String(20),
        default="uploaded",
        server_default="uploaded",
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    workspace: Mapped["Workspace"] = relationship(
        back_populates="documents",
    )

    uploader: Mapped["UserProfile"] = relationship(
        back_populates="uploaded_documents",
        foreign_keys=[uploaded_by_user_id],
    )
