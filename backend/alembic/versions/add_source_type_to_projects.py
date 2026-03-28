"""add source_type to projects

Revision ID: add_source_type_001
Revises: 73889a94a455
Create Date: 2024-01-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'add_source_type_001'
down_revision = '73889a94a455'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # add source_type Field used to distinguish project source types
    # 'repository' - Remote warehouse project (GitHub/GitLab)
    # 'zip' - ZIPUpload project
    op.add_column('projects', sa.Column('source_type', sa.String(20), nullable=True, server_default='repository'))
    
    # Update based on existing data source_type
    # if repository_url is empty or is null, then set to 'zip'
    op.execute("""
        UPDATE projects 
        SET source_type = CASE 
            WHEN repository_url IS NULL OR repository_url = '' THEN 'zip'
            ELSE 'repository'
        END
    """)


def downgrade() -> None:
    op.drop_column('projects', 'source_type')
