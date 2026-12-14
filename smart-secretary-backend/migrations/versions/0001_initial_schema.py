from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None
def upgrade():
    op.create_table("tenants",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name",sa.String(180),nullable=False),sa.Column("slug",sa.String(100),nullable=False,unique=True),
        sa.Column("timezone",sa.String(60),server_default="Asia/Tehran"),
        sa.Column("is_active",sa.Boolean(),server_default=sa.true()),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False))
    op.create_table("users",
        sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True),
        sa.Column("tenant_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("tenants.id",ondelete="CASCADE"),nullable=False),
        sa.Column("email",sa.String(255),nullable=False),sa.Column("full_name",sa.String(180),nullable=False),
        sa.Column("password_hash",sa.String(255),nullable=False),sa.Column("role",sa.String(30),server_default="admin"),
        sa.Column("is_active",sa.Boolean(),server_default=sa.true()),sa.UniqueConstraint("tenant_id","email"))
    for table, cols in {
        "doctors":[("full_name",sa.String(180),False),("specialty",sa.String(180),True),("is_active",sa.Boolean(),True)],
        "services":[("name",sa.String(180),False),("duration_minutes",sa.Integer(),True),("price",sa.Numeric(12,2),True),("description",sa.Text(),True),("is_active",sa.Boolean(),True)],
        "patients":[("full_name",sa.String(180),False),("phone",sa.String(40),False),("email",sa.String(255),True),("notes",sa.Text(),True),("created_at",sa.DateTime(timezone=True),True)],
    }.items():
        definitions=[sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True),
                     sa.Column("tenant_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("tenants.id",ondelete="CASCADE"),nullable=False)]
        for n,t,opt in cols: definitions.append(sa.Column(n,t,nullable=not opt))
        if table=="patients": definitions.append(sa.UniqueConstraint("tenant_id","phone"))
        op.create_table(table,*definitions); op.create_index(f"ix_{table}_tenant_id",table,["tenant_id"])
    op.create_table("appointments",
        sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True),
        sa.Column("tenant_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("tenants.id",ondelete="CASCADE"),nullable=False),
        sa.Column("patient_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("patients.id"),nullable=False),
        sa.Column("doctor_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("doctors.id"),nullable=False),
        sa.Column("service_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("services.id"),nullable=False),
        sa.Column("start_at",sa.DateTime(timezone=True),nullable=False),sa.Column("end_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("status",sa.String(30),server_default="confirmed"),sa.Column("notes",sa.Text(),server_default=""),
        sa.Column("idempotency_key",sa.String(100),nullable=True),
        sa.UniqueConstraint("tenant_id","idempotency_key",name="uq_appointment_idempotency"))
    op.create_index("ix_appointments_tenant_id","appointments",["tenant_id"])
    op.create_index("ix_appointments_start_at","appointments",["start_at"])
    op.create_index("ix_appointments_tenant_doctor_start","appointments",["tenant_id","doctor_id","start_at"])
    # PostgreSQL exclusion constraint closes the race between concurrent booking requests.
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute("""
        ALTER TABLE appointments ADD CONSTRAINT ex_appointment_doctor_time_overlap
        EXCLUDE USING gist (
            tenant_id WITH =,
            doctor_id WITH =,
            tstzrange(start_at, end_at, '[)') WITH &&
        ) WHERE (status IN ('confirmed', 'pending'))
    """)
    for table in ["conversations","messages","agent_tasks","integrations"]:
        if table=="conversations":
            cols=[sa.Column("patient_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("patients.id"),nullable=True),sa.Column("channel",sa.String(30),server_default="web"),sa.Column("external_id",sa.String(180),server_default=""),sa.Column("status",sa.String(30),server_default="open"),sa.Column("assigned_to_human",sa.Boolean(),server_default=sa.false()),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False)]
        elif table=="messages":
            cols=[sa.Column("conversation_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("conversations.id",ondelete="CASCADE"),nullable=False),sa.Column("direction",sa.String(20),nullable=False),sa.Column("content",sa.Text(),nullable=False),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False)]
        elif table=="agent_tasks":
            cols=[sa.Column("conversation_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("conversations.id"),nullable=True),sa.Column("title",sa.String(180),nullable=False),sa.Column("description",sa.Text(),server_default=""),sa.Column("status",sa.String(30),server_default="pending"),sa.Column("priority",sa.String(20),server_default="normal"),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False)]
        else:
            cols=[sa.Column("provider",sa.String(40),nullable=False),sa.Column("config",postgresql.JSONB(),server_default=sa.text("'{}'::jsonb")),sa.Column("is_active",sa.Boolean(),server_default=sa.false())]
        op.create_table(table,sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True),
                        sa.Column("tenant_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("tenants.id",ondelete="CASCADE"),nullable=False),*cols)
        op.create_index(f"ix_{table}_tenant_id",table,["tenant_id"])
        if table=="messages": op.create_index("ix_messages_conversation_id","messages",["conversation_id"])

    op.create_table("doctor_schedules",
        sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True),
        sa.Column("tenant_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("tenants.id",ondelete="CASCADE"),nullable=False),
        sa.Column("doctor_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("doctors.id",ondelete="CASCADE"),nullable=False),
        sa.Column("weekday",sa.Integer(),nullable=False),
        sa.Column("start_time",sa.Time(),nullable=False),sa.Column("end_time",sa.Time(),nullable=False),
        sa.Column("slot_minutes",sa.Integer(),server_default="30",nullable=False),
        sa.Column("is_active",sa.Boolean(),server_default=sa.true(),nullable=False))
    op.create_index("ix_doctor_schedules_tenant_id","doctor_schedules",["tenant_id"])
    op.create_index("ix_doctor_schedules_doctor_id","doctor_schedules",["doctor_id"])
    op.create_table("audit_logs",
        sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True),
        sa.Column("tenant_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("tenants.id",ondelete="CASCADE"),nullable=False),
        sa.Column("actor_user_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("users.id",ondelete="SET NULL"),nullable=True),
        sa.Column("action",sa.String(100),nullable=False),sa.Column("entity_type",sa.String(80),nullable=False),
        sa.Column("entity_id",sa.String(100),server_default="",nullable=False),
        sa.Column("details",postgresql.JSONB(),server_default=sa.text("'{}'::jsonb"),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False))
    op.create_index("ix_audit_logs_tenant_id","audit_logs",["tenant_id"])
    op.create_index("ix_audit_tenant_created","audit_logs",["tenant_id","created_at"])
    op.create_table("notifications",
        sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True),
        sa.Column("tenant_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("tenants.id",ondelete="CASCADE"),nullable=False),
        sa.Column("appointment_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("appointments.id",ondelete="SET NULL"),nullable=True),
        sa.Column("channel",sa.String(30),server_default="sms",nullable=False),
        sa.Column("recipient",sa.String(255),nullable=False),sa.Column("message",sa.Text(),nullable=False),
        sa.Column("status",sa.String(30),server_default="queued",nullable=False),
        sa.Column("provider_message_id",sa.String(180),server_default="",nullable=False),
        sa.Column("error",sa.Text(),server_default="",nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False))
    op.create_index("ix_notifications_tenant_id","notifications",["tenant_id"])

def downgrade():
    for t in ["notifications","audit_logs","doctor_schedules","integrations","agent_tasks","messages","conversations","appointments","patients","services","doctors","users","tenants"]:
        op.drop_table(t)
