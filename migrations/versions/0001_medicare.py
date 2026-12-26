"""Create any missing MediCare tables. Never drops or changes existing ones."""
from alembic import op
from app.extensions import db

revision = "0001_medicare"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    db.metadata.create_all(bind=op.get_bind())  # skips tables that already exist

def downgrade():
    pass  # deliberately keeps all data
