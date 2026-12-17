"""auth schema: tenants, users, roles, user_roles."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from denial_agent.domain.enums import RoleName

from .base import AUTH, Base, created_at_col, enum_check, uuid_pk


class Tenant(Base):
    """A provider organisation / billing entity that owns patients, claims and investigations."""

    __tablename__ = "tenants"
    __table_args__ = {"schema": AUTH}

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_code: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    created_at: Mapped[datetime] = created_at_col()


class Role(Base):
    """RBAC role. Permissions are enforced in code (security.rbac); this table is the catalogue."""

    __tablename__ = "roles"
    __table_args__ = (enum_check("name", RoleName), {"schema": AUTH})

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)


class User(Base):
    """A staff user belonging to exactly one tenant."""

    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("tenant_id", "id"), {"schema": AUTH})

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey(f"{AUTH}.tenants.id"), nullable=False, index=True
    )
    email: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    created_at: Mapped[datetime] = created_at_col()

    roles: Mapped[list[Role]] = relationship(
        secondary=f"{AUTH}.user_roles", lazy="selectin", order_by="Role.name"
    )


class UserRole(Base):
    """Many-to-many assignment of roles to users."""

    __tablename__ = "user_roles"
    __table_args__ = {"schema": AUTH}

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey(f"{AUTH}.users.id", ondelete="CASCADE"), primary_key=True
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey(f"{AUTH}.roles.id"), primary_key=True, index=True
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
