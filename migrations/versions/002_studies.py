import sqlalchemy as sa
from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    if not sa.inspect(op.get_bind()).has_table("studies"):
        op.create_table(
            "studies",
            sa.Column("id", sa.String(100), primary_key=True),
            sa.Column("kind", sa.String(24), nullable=False),
            sa.Column("data", sa.JSON(), nullable=False),
        )


def downgrade():
    op.drop_table("studies")
