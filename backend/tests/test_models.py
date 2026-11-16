from sqlalchemy.orm import configure_mappers

from app.db.base import Base
from app.db.models import (
    Document,
    UserProfile,
    Workspace,
    WorkspaceMember,
)


def test_all_models_are_registered() -> None:
    assert set(Base.metadata.tables) == {
        "user_profiles",
        "workspaces",
        "workspace_members",
        "documents",
    }


def test_workspace_owner_foreign_key() -> None:
    foreign_keys = Workspace.__table__.c.owner_user_id.foreign_keys

    assert any(
        foreign_key.target_fullname == "user_profiles.id"
        for foreign_key in foreign_keys
    )


def test_workspace_member_unique_constraint() -> None:
    constraints = WorkspaceMember.__table__.constraints # pyright: ignore[reportAttributeAccessIssue]

    assert any(
        constraint.name == "workspace_user_unique"
        for constraint in constraints
    )


def test_workspace_member_role_constraint() -> None:
    constraints = WorkspaceMember.__table__.constraints # pyright: ignore[reportAttributeAccessIssue]

    assert any(
        constraint.name == "ck_workspace_members_workspace_role_allowed"
        for constraint in constraints
    )


def test_document_workspace_index_exists() -> None:
    indexes = Document.__table__.indexes # pyright: ignore[reportAttributeAccessIssue]

    assert any(
        index.name == "ix_documents_workspace_status"
        for index in indexes
    )


def test_document_size_constraint_exists() -> None:
    constraints = Document.__table__.constraints # pyright: ignore[reportAttributeAccessIssue]

    assert any(
        constraint.name == "ck_documents_document_size_nonnegative"
        for constraint in constraints
    )


def test_sqlalchemy_relationships_configure() -> None:
    configure_mappers()

    assert hasattr(UserProfile, "memberships")
    assert hasattr(Workspace, "documents")
    assert hasattr(WorkspaceMember, "workspace")
    assert hasattr(Document, "uploader")
