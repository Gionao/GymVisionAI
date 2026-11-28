"""Create the initial organization-scoped PostgreSQL schema."""
from alembic import op
from sqlalchemy import insert
from sqlalchemy.schema import CreateSchema, DropSchema

from gymvision_api.schema_v1 import LOCAL_ORG, SCHEMAS, metadata, organizations

revision = "0001_persistence"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    for schema in SCHEMAS:
        op.execute(CreateSchema(schema))
    metadata.create_all(op.get_bind(), checkfirst=False)
    op.execute(insert(organizations).inline().values(id=LOCAL_ORG, slug="local"))


def downgrade():
    metadata.drop_all(op.get_bind(), checkfirst=False)
    for schema in reversed(SCHEMAS):
        op.execute(DropSchema(schema))
