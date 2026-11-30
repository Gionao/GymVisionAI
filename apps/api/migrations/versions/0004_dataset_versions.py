"""Add immutable dataset manifests and revocation/deletion tracking."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0004_dataset_versions"
down_revision = "0003_replay_proxy"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "dataset_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("iam.organizations.id"), nullable=False),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("manifest", postgresql.JSONB(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("deletion_confirmed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("organization_id", "name", "version", name="uq_dataset_versions_number"),
        schema="media",
    )

    op.create_table(
        "training_revocations",
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("iam.organizations.id"), primary_key=True),
        sa.Column("reference", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        schema="media",
    )


def downgrade():
    op.drop_table("training_revocations", schema="media")
    op.drop_table("dataset_versions", schema="media")
