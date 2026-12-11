"""Track the source revision and exact recruiter PDF for new documents."""

from alembic import op
import sqlalchemy as sa

revision = "0011_application_packages"
down_revision = "0010_document_quality"
branch_labels = depends_on = None


def upgrade():
    op.add_column("generated_document", sa.Column("input_revision", sa.String(), nullable=True))
    op.add_column("generated_document", sa.Column("pdf_sha256", sa.String(), nullable=True))


def downgrade():
    with op.batch_alter_table("generated_document") as table:
        table.drop_column("pdf_sha256")
        table.drop_column("input_revision")
