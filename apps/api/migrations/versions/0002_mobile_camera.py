"""Add a browser camera kind while retaining existing iPhone inventory entries."""
from alembic import op

revision = "0002_mobile_camera"
down_revision = "0001_persistence"
branch_labels = None
depends_on = None

LEGACY = "'usb','integrated','virtual','capture_card','ip','iphone','rtmp'"


def replace_constraint(kinds):
    op.drop_constraint(op.f("ck_cameras_kind"), "cameras", schema="capture", type_="check")
    op.create_check_constraint(op.f("ck_cameras_kind"), "cameras", f"kind IN ({kinds})", schema="capture")


def upgrade():
    replace_constraint(LEGACY + ",'smartphone'")


def downgrade():
    op.execute("UPDATE capture.cameras SET kind = 'iphone' WHERE kind = 'smartphone'")
    replace_constraint(LEGACY)
