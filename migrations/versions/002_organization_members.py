"""Add organization_members table

Revision ID: 002_org_members
Revises: 001_initial
Create Date: 2026-06-13
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "002_org_members"
down_revision: Union[str, None] = "001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "organization_members",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column(
            "joined_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=True,
        ),
        sa.Column("invited_by", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["invited_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "organization_id", name="uq_org_member_user_org"),
    )
    op.create_index(
        op.f("ix_organization_members_id"), "organization_members", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_organization_members_user_id"),
        "organization_members",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_organization_members_organization_id"),
        "organization_members",
        ["organization_id"],
        unique=False,
    )

    connection = op.get_bind()
    users = connection.execute(
        sa.text(
            "SELECT id, organization_id, is_doctor FROM users WHERE organization_id IS NOT NULL"
        )
    ).fetchall()
    for user in users:
        role = "clinician" if user.is_doctor else "patient"
        connection.execute(
            sa.text(
                "INSERT INTO organization_members (user_id, organization_id, role) "
                "VALUES (:user_id, :organization_id, :role)"
            ),
            {"user_id": user.id, "organization_id": user.organization_id, "role": role},
        )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_organization_members_organization_id"), table_name="organization_members"
    )
    op.drop_index(
        op.f("ix_organization_members_user_id"), table_name="organization_members"
    )
    op.drop_index(op.f("ix_organization_members_id"), table_name="organization_members")
    op.drop_table("organization_members")
