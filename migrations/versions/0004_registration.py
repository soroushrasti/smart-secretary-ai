from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
revision = "0004_registration"
down_revision = "0003_documents"
branch_labels = None
depends_on = None
def upgrade():
    for t in ("doctors", "patients"):
        op.add_column(t, sa.Column("user_id", postgresql.UUID(as_uuid=True),
                                   sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
        op.create_index(f"ix_{t}_user_id", t, ["user_id"])
def downgrade():
    for t in ("doctors", "patients"):
        op.drop_index(f"ix_{t}_user_id", table_name=t)
        op.drop_column(t, "user_id")
