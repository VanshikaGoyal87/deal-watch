"""Index alert thresholds within each listing."""
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.create_index("watch_targets", "subscriptions", ["listing_id", "target_paise"])


def downgrade():
    op.drop_index("watch_targets", table_name="subscriptions")
