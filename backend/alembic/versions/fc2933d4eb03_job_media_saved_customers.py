"""Job media and saved/one-off customers. Additive; existing customers stay saved."""

import sqlalchemy as sa

from alembic import op

revision = "fc2933d4eb03"
down_revision = "fb1822c3da02"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "customers", sa.Column("is_saved", sa.Boolean(), nullable=False, server_default=sa.true())
    )
    op.create_table(
        "task_media",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "task_id", sa.Uuid(), sa.ForeignKey("tasks.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("file_name", sa.String(255), nullable=False),
        sa.Column("storage_key", sa.String(512), unique=True, nullable=False),
        sa.Column("mime_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("uploaded_by_name", sa.String(255), nullable=False),
    )
    op.create_index("ix_task_media_task_id", "task_media", ["task_id"])


def downgrade():
    op.drop_table("task_media")
    op.drop_column("customers", "is_saved")
