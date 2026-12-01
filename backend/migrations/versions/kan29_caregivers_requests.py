"""Add KAN-29 caregiver active flag, request status reason, Rejected status, and query indexes."""

from alembic import op
import sqlalchemy as sa

revision = "kan29_caregivers_requests"
down_revision = "kan28_profiles_tasks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_context().dialect.name == "postgresql":
        op.execute("ALTER TYPE servicerequeststatus ADD VALUE IF NOT EXISTS 'REJECTED'")

    op.add_column(
        "caregiver_profiles",
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "service_requests",
        sa.Column("status_reason", sa.Text(), nullable=True),
    )
    op.create_index(
        "ix_service_requests_family_status",
        "service_requests",
        ["family_user_id", "status", "id"],
    )
    op.create_index(
        "ix_service_requests_caregiver_status",
        "service_requests",
        ["caregiver_user_id", "status", "id"],
    )
    op.create_index(
        "ix_service_requests_recipient",
        "service_requests",
        ["recipient_id", "id"],
    )


def downgrade() -> None:
    op.drop_index("ix_service_requests_recipient", table_name="service_requests")
    op.drop_index("ix_service_requests_caregiver_status", table_name="service_requests")
    op.drop_index("ix_service_requests_family_status", table_name="service_requests")
    op.drop_column("service_requests", "status_reason")
    op.drop_column("caregiver_profiles", "is_active")
