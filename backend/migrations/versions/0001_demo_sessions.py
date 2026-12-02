import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def upgrade():
    op.create_table("demo_sessions",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("key_hash", sa.String(64), nullable=False),
        sa.Column("persona", sa.String(20), nullable=False),
        sa.Column("state", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("turns", sa.Integer(), nullable=False),
        sa.Column("voice_calls", sa.Integer(), nullable=False))
    op.create_table("daily_budgets", sa.Column("key", sa.String(100), primary_key=True),
                    sa.Column("count", sa.Integer(), nullable=False))


def downgrade():
    op.drop_table("daily_budgets")
    op.drop_table("demo_sessions")
