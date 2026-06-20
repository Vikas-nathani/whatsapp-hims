"""Initial schema

Revision ID: 001_initial_schema
Revises:
Create Date: 2026-04-27
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


gender_enum = sa.Enum("male", "female", "other", name="gender_enum")
appointment_status_enum = sa.Enum(
    "booked",
    "confirmed",
    "cancelled",
    "rescheduled",
    "missed",
    "completed",
    name="appointment_status_enum",
)
message_direction_enum = sa.Enum("inbound", "outbound", name="message_direction_enum")
message_status_enum = sa.Enum("sent", "delivered", "read", "failed", "received", name="message_status_enum")
waitlist_status_enum = sa.Enum("waiting", "booked", "skipped", name="waitlist_status_enum")


def upgrade() -> None:
    """Create all middleware domain tables with constraints and indexes."""

    bind = op.get_bind()
    gender_enum.create(bind, checkfirst=True)
    appointment_status_enum.create(bind, checkfirst=True)
    message_direction_enum.create(bind, checkfirst=True)
    message_status_enum.create(bind, checkfirst=True)
    waitlist_status_enum.create(bind, checkfirst=True)

    op.create_table(
        "patients",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=False),
        sa.Column("age", sa.Integer(), nullable=True),
        sa.Column("gender", gender_enum, nullable=True),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("patient_ref_id", sa.String(length=50), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("phone", name="uq_patients_phone"),
    )
    op.create_index("ix_patients_phone", "patients", ["phone"], unique=True)

    op.create_table(
        "appointments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("doctor_name", sa.String(length=100), nullable=False),
        sa.Column("department", sa.String(length=100), nullable=False),
        sa.Column("hospital", sa.String(length=100), nullable=False),
        sa.Column("appointment_datetime", sa.DateTime(), nullable=False),
        sa.Column("status", appointment_status_enum, nullable=False, server_default="booked"),
        sa.Column("appointment_ref_id", sa.String(length=50), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], name="fk_appointments_patient_id", ondelete="CASCADE"),
    )
    op.create_index("ix_appointments_patient_id", "appointments", ["patient_id"], unique=False)
    op.create_index("ix_appointments_datetime", "appointments", ["appointment_datetime"], unique=False)
    op.create_index("ix_appointments_status", "appointments", ["status"], unique=False)

    op.create_table(
        "chief_complaints",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=True),
        sa.Column("complaint_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], name="fk_chief_complaints_patient_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["appointments.id"],
            name="fk_chief_complaints_appointment_id",
            ondelete="SET NULL",
        ),
    )
    op.create_index("ix_chief_complaints_patient_id", "chief_complaints", ["patient_id"], unique=False)

    op.create_table(
        "message_logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("phone", sa.String(length=20), nullable=False),
        sa.Column("direction", message_direction_enum, nullable=False),
        sa.Column("template_name", sa.String(length=100), nullable=True),
        sa.Column("message_body", sa.Text(), nullable=False),
        sa.Column("status", message_status_enum, nullable=False, server_default="sent"),
        sa.Column("wati_message_id", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_message_logs_phone", "message_logs", ["phone"], unique=False)
    op.create_index("ix_message_logs_status", "message_logs", ["status"], unique=False)

    op.create_table(
        "waitlist",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("doctor_name", sa.String(length=100), nullable=False),
        sa.Column("department", sa.String(length=100), nullable=False),
        sa.Column("status", waitlist_status_enum, nullable=False, server_default="waiting"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], name="fk_waitlist_patient_id", ondelete="CASCADE"),
    )
    op.create_index("ix_waitlist_patient_id", "waitlist", ["patient_id"], unique=False)
    op.create_index("ix_waitlist_status", "waitlist", ["status"], unique=False)

    op.create_table(
        "doctors",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("department", sa.String(length=100), nullable=False),
        sa.Column("hospital", sa.String(length=100), nullable=False),
        sa.Column("qualification", sa.String(length=100), nullable=True),
        sa.Column("available", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_doctors_department", "doctors", ["department"], unique=False)
    op.create_index("ix_doctors_available", "doctors", ["available"], unique=False)

    op.create_table(
        "departments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("hospital", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("name", "hospital", name="uq_departments_name_hospital"),
    )

    op.create_table(
        "slots",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("doctor_id", sa.Integer(), nullable=False),
        sa.Column("slot_datetime", sa.DateTime(), nullable=False),
        sa.Column("is_booked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("appointment_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["doctor_id"], ["doctors.id"], name="fk_slots_doctor_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["appointment_id"], ["appointments.id"], name="fk_slots_appointment_id", ondelete="SET NULL"),
        sa.UniqueConstraint("doctor_id", "slot_datetime", name="uq_slots_doctor_datetime"),
    )
    op.create_index("ix_slots_doctor_id", "slots", ["doctor_id"], unique=False)
    op.create_index("ix_slots_datetime", "slots", ["slot_datetime"], unique=False)
    op.create_index("ix_slots_is_booked", "slots", ["is_booked"], unique=False)


def downgrade() -> None:
    """Drop all middleware domain tables and enum types in reverse order."""

    op.drop_index("ix_slots_is_booked", table_name="slots")
    op.drop_index("ix_slots_datetime", table_name="slots")
    op.drop_index("ix_slots_doctor_id", table_name="slots")
    op.drop_table("slots")

    op.drop_table("departments")

    op.drop_index("ix_doctors_available", table_name="doctors")
    op.drop_index("ix_doctors_department", table_name="doctors")
    op.drop_table("doctors")

    op.drop_index("ix_waitlist_status", table_name="waitlist")
    op.drop_index("ix_waitlist_patient_id", table_name="waitlist")
    op.drop_table("waitlist")

    op.drop_index("ix_message_logs_status", table_name="message_logs")
    op.drop_index("ix_message_logs_phone", table_name="message_logs")
    op.drop_table("message_logs")

    op.drop_index("ix_chief_complaints_patient_id", table_name="chief_complaints")
    op.drop_table("chief_complaints")

    op.drop_index("ix_appointments_status", table_name="appointments")
    op.drop_index("ix_appointments_datetime", table_name="appointments")
    op.drop_index("ix_appointments_patient_id", table_name="appointments")
    op.drop_table("appointments")

    op.drop_index("ix_patients_phone", table_name="patients")
    op.drop_table("patients")

    bind = op.get_bind()
    waitlist_status_enum.drop(bind, checkfirst=True)
    message_status_enum.drop(bind, checkfirst=True)
    message_direction_enum.drop(bind, checkfirst=True)
    appointment_status_enum.drop(bind, checkfirst=True)
    gender_enum.drop(bind, checkfirst=True)
