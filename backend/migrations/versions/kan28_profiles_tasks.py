"""Extend KAN-27 care profiles, responsible contacts and daily tasks."""

import re

from alembic import op
import sqlalchemy as sa

revision = "kan28_profiles_tasks"
down_revision = "care_schema"
branch_labels = None
depends_on = None

_LOCAL_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_PHONE_IN_TEXT = re.compile(r"(?<![\w+])\+?[0-9](?:[ ()\t-]*[0-9]){7,14}(?!\w)")


def upgrade():
    op.add_column("care_recipients", sa.Column("required_activities", sa.Text()))
    contacts = op.create_table(
        "care_contacts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("recipient_id", sa.Integer(), sa.ForeignKey("care_recipients.id"), nullable=False),
        sa.Column("full_name", sa.String(120)),
        sa.Column("phone", sa.String(16), nullable=False),
        sa.Column("relationship_to_recipient", sa.String(80)),
        sa.Column("contact_type", sa.String(12), nullable=False),
        sa.CheckConstraint("length(phone) BETWEEN 8 AND 16", name="ck_care_contacts_phone_length"),
        sa.CheckConstraint(
            "contact_type IN ('responsible', 'emergency')", name="ck_care_contacts_type"
        ),
    )
    op.create_index("ix_care_contacts_recipient_id", "care_contacts", ["recipient_id"])
    op.add_column("daily_tasks", sa.Column("medication_name", sa.String(160)))
    op.add_column("daily_tasks", sa.Column("instructions", sa.Text()))
    op.create_index("ix_daily_tasks_recipient_due", "daily_tasks", ["recipient_id", "due_time", "id"])
    op.create_index(
        "ix_daily_tasks_responsible_due", "daily_tasks", ["assigned_caregiver_id", "due_time", "id"]
    )
    op.execute("UPDATE daily_tasks SET medication_name = title WHERE task_type = 'medication'")

    if op.get_context().as_sql:
        op.execute("-- Schema-only SQL for clean databases. Use the online migration for legacy data.")
        return

    connection = op.get_bind()
    legacy = connection.execute(sa.text("SELECT id, emergency_contacts FROM care_recipients"))
    for recipient_id, raw_contacts in legacy:
        phones = dict.fromkeys(
            re.sub(r"[ ()\t-]", "", match.group())
            for match in _PHONE_IN_TEXT.finditer(raw_contacts.translate(_LOCAL_DIGITS))
        )
        if phones:
            connection.execute(contacts.insert(), [
                {"recipient_id": recipient_id, "phone": phone, "contact_type": "emergency"}
                for phone in phones
            ])


def downgrade():
    op.drop_index("ix_daily_tasks_recipient_due", table_name="daily_tasks")
    op.drop_index("ix_daily_tasks_responsible_due", table_name="daily_tasks")
    op.drop_column("daily_tasks", "instructions")
    op.drop_column("daily_tasks", "medication_name")
    op.drop_table("care_contacts")
    op.drop_column("care_recipients", "required_activities")
