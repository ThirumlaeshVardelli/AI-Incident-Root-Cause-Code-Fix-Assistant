import sqlalchemy as sa
from alembic import op

revision = "001"
down_revision = None


def upgrade():
    if sa.inspect(op.get_bind()).has_table("incidents"):
        return
    op.create_table(
        "incidents",
        sa.Column("id", sa.Integer, primary_key=True),
        *[
            sa.Column(name, sa.String, nullable=False)
            for name in ("created", "status", "decision")
        ],
        *[
            sa.Column(name, sa.JSON, nullable=False)
            for name in ("data", "repo", "result", "history", "stages")
        ],
        sa.Column("seconds", sa.Float, nullable=False),
    )


def downgrade():
    op.drop_table("incidents")
