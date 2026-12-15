from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
revision = "0003_documents"
down_revision = "0002_scheduling_audit"
branch_labels = None
depends_on = None
def upgrade():
    op.create_table("documents",
        sa.Column("id",postgresql.UUID(as_uuid=True),primary_key=True),
        sa.Column("tenant_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("tenants.id",ondelete="CASCADE"),nullable=False),
        sa.Column("patient_id",postgresql.UUID(as_uuid=True),sa.ForeignKey("patients.id",ondelete="SET NULL"),nullable=True),
        sa.Column("uploaded_by",postgresql.UUID(as_uuid=True),sa.ForeignKey("users.id",ondelete="SET NULL"),nullable=True),
        sa.Column("original_filename",sa.String(255),nullable=False),sa.Column("object_key",sa.String(500),nullable=False,unique=True),
        sa.Column("content_type",sa.String(120),nullable=False),sa.Column("size_bytes",sa.Integer(),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False))
    op.create_index("ix_documents_tenant_id","documents",["tenant_id"])
def downgrade():
    op.drop_table("documents")
