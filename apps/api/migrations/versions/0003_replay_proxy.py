"""Register the optional clean proxy alongside the existing pose artifacts."""
from alembic import op

revision = "0003_replay_proxy"
down_revision = "0002_mobile_camera"
branch_labels = None
depends_on = None

LEGACY_KINDS = "'landmarks','overlay','mapping'"


def replace_constraint(kinds):
    name = op.f("ck_pose_artifacts_kind")
    op.drop_constraint(name, "pose_artifacts", schema="analysis", type_="check")
    op.create_check_constraint(name, "pose_artifacts", f"kind IN ({kinds})", schema="analysis")


def upgrade():
    replace_constraint(LEGACY_KINDS + ",'clean'")


def downgrade():
    op.execute("DELETE FROM analysis.pose_artifacts WHERE kind = 'clean'")
    replace_constraint(LEGACY_KINDS)
