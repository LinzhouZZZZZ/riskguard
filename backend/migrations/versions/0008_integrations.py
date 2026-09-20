"""Per-organisation API credentials and encrypted webhook endpoints."""
from alembic import op
import sqlalchemy as sa

revision='0008'
down_revision='0007'
branch_labels=None
depends_on=None

def record_columns():
    return [sa.Column('id',sa.String(36),primary_key=True),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False),
            sa.Column('organisation_id',sa.String(36),sa.ForeignKey('organisations.id'),nullable=False)]

def upgrade():
    op.create_table('integration_credentials',*record_columns(),sa.Column('name',sa.String(100),nullable=False),
        sa.Column('key_prefix',sa.String(20),nullable=False),sa.Column('key_hash',sa.String(64),nullable=False,unique=True),
        sa.Column('enabled',sa.Boolean(),nullable=False),sa.Column('expires_at',sa.DateTime(timezone=True)),
        sa.Column('last_used_at',sa.DateTime(timezone=True)),sa.Column('created_by',sa.String(36),sa.ForeignKey('users.id')),
        sa.UniqueConstraint('organisation_id','name'))
    op.create_table('webhook_endpoints',*record_columns(),sa.Column('url',sa.String(2048),nullable=False),
        sa.Column('secret_ciphertext',sa.Text(),nullable=False),sa.Column('enabled',sa.Boolean(),nullable=False),
        sa.Column('updated_at',sa.DateTime(timezone=True),nullable=False),sa.Column('updated_by',sa.String(36),sa.ForeignKey('users.id')),
        sa.UniqueConstraint('organisation_id'))
    for table in ['integration_credentials','webhook_endpoints']:
        op.create_index(f'ix_{table}_organisation_id',table,['organisation_id'])
        op.execute(f'ALTER TABLE {table} ENABLE ROW LEVEL SECURITY')
        op.execute(f"CREATE POLICY {table}_organisation_isolation ON {table} USING (organisation_id = current_setting('app.current_organisation', true)) WITH CHECK (organisation_id = current_setting('app.current_organisation', true))")

def downgrade():
    op.drop_table('webhook_endpoints')
    op.drop_table('integration_credentials')
