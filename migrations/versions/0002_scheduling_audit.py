from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
revision = "0002_scheduling_audit"
down_revision = "0001_initial"
branch_labels = None
depends_on = None
def upgrade():
    op.create_table("working_hours",
        sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True),
        sa.Column("tenant_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("tenants.id",ondelete="CASCADE"),nullable=False),
        sa.Column("doctor_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("doctors.id",ondelete="CASCADE"),nullable=False),
        sa.Column("weekday",sa.Integer(),nullable=False),
        sa.Column("start_time",sa.String(5),nullable=False),
        sa.Column("end_time",sa.String(5),nullable=False),
        sa.Column("slot_minutes",sa.Integer(),server_default="30"),
        sa.Column("is_active",sa.Boolean(),server_default=sa.true()),
        sa.UniqueConstraint("tenant_id","doctor_id","weekday","start_time"))
    op.create_index("ix_working_hours_tenant_id","working_hours",["tenant_id"])
    op.create_table("clinic_holidays",
        sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True),
        sa.Column("tenant_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("tenants.id",ondelete="CASCADE"),nullable=False),
        sa.Column("holiday_date",sa.String(10),nullable=False),
        sa.Column("title",sa.String(180),server_default=""))
    op.create_index("ix_clinic_holidays_tenant_id","clinic_holidays",["tenant_id"])
    op.create_table("audit_events",
        sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True),
        sa.Column("tenant_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("tenants.id",ondelete="CASCADE"),nullable=False),
        sa.Column("actor_user_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("users.id"),nullable=True),
        sa.Column("action",sa.String(100),nullable=False),
        sa.Column("resource_type",sa.String(80),nullable=False),
        sa.Column("resource_id",sa.String(100),server_default=""),
        sa.Column("metadata_json",postgresql.JSONB(),server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False))
    op.create_index("ix_audit_events_tenant_id","audit_events",["tenant_id"])
    op.create_table("notification_logs",
        sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True),
        sa.Column("tenant_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("tenants.id",ondelete="CASCADE"),nullable=False),
        sa.Column("appointment_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("appointments.id"),nullable=True),
        sa.Column("channel",sa.String(30),nullable=False),
        sa.Column("recipient",sa.String(180),nullable=False),
        sa.Column("status",sa.String(30),server_default="queued"),
        sa.Column("provider_message_id",sa.String(180),server_default=""),
        sa.Column("error_message",sa.Text(),server_default=""),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False))
    op.create_index("ix_notification_logs_tenant_id","notification_logs",["tenant_id"])

    op.create_table("doctor_schedules",
        sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True),
        sa.Column("tenant_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("tenants.id",ondelete="CASCADE"),nullable=False),
        sa.Column("doctor_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("doctors.id",ondelete="CASCADE"),nullable=False),
        sa.Column("weekday",sa.Integer(),nullable=False),sa.Column("start_time",sa.Time(),nullable=False),
        sa.Column("end_time",sa.Time(),nullable=False),sa.Column("slot_minutes",sa.Integer(),server_default="30"),
        sa.Column("is_active",sa.Boolean(),server_default=sa.true()))
    op.create_index("ix_doctor_schedules_tenant_id","doctor_schedules",["tenant_id"])
    op.create_index("ix_doctor_schedules_doctor_id","doctor_schedules",["doctor_id"])
    op.create_table("audit_logs",
        sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True),
        sa.Column("tenant_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("tenants.id",ondelete="CASCADE"),nullable=False),
        sa.Column("actor_user_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("users.id",ondelete="SET NULL"),nullable=True),
        sa.Column("action",sa.String(100),nullable=False),sa.Column("entity_type",sa.String(80),nullable=False),
        sa.Column("entity_id",sa.String(100),server_default=""),sa.Column("details",postgresql.JSONB(),server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False))
    op.create_index("ix_audit_logs_tenant_id","audit_logs",["tenant_id"])
    op.create_index("ix_audit_tenant_created","audit_logs",["tenant_id","created_at"])
    op.create_table("notifications",
        sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True),
        sa.Column("tenant_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("tenants.id",ondelete="CASCADE"),nullable=False),
        sa.Column("appointment_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("appointments.id",ondelete="SET NULL"),nullable=True),
        sa.Column("channel",sa.String(30),server_default="sms"),sa.Column("recipient",sa.String(255),nullable=False),
        sa.Column("message",sa.Text(),nullable=False),sa.Column("status",sa.String(30),server_default="queued"),
        sa.Column("provider_message_id",sa.String(180),server_default=""),sa.Column("error",sa.Text(),server_default=""),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False))
    op.create_index("ix_notifications_tenant_id","notifications",["tenant_id"])

def downgrade():
    for t in ["notifications","audit_logs","doctor_schedules","notification_logs","audit_events","clinic_holidays","working_hours"]:
        op.drop_table(t)
