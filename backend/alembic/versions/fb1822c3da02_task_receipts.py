"""Material receipt photos and explicit add-later history.

Revision ID: fb1822c3da02
Revises: fa0711b2c901
"""

import sqlalchemy as sa

from alembic import op

revision = "fb1822c3da02"
down_revision = "fa0711b2c901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "task_receipts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "task_id", sa.Uuid(), sa.ForeignKey("tasks.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("decision", sa.String(16), nullable=False),
        sa.Column("materials_cost", sa.Numeric(10, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("actor_name", sa.String(255), nullable=False),
        sa.Column("file_name", sa.String(255)),
        sa.Column("storage_key", sa.String(512), unique=True),
        sa.Column("mime_type", sa.String(100)),
        sa.Column("size_bytes", sa.BigInteger()),
        sa.CheckConstraint("decision IN ('attached', 'deferred')", name="ck_task_receipt_decision"),
        sa.CheckConstraint(
            "(decision = 'attached' AND storage_key IS NOT NULL AND file_name IS NOT NULL AND mime_type IS NOT NULL AND size_bytes > 0) OR (decision = 'deferred' AND storage_key IS NULL)",
            name="ck_task_receipt_file",
        ),
    )
    op.create_index("ix_task_receipts_task_id", "task_receipts", ["task_id"])


def downgrade():
    op.drop_table("task_receipts")
