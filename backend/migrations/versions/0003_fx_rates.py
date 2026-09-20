"""Versioned FX rates for reproducible normalized monetary features."""
from alembic import op
import sqlalchemy as sa

revision='0003'
down_revision='0002'
branch_labels=None
depends_on=None

def upgrade():
    op.create_table('fx_rates',
        sa.Column('base_currency',sa.String(3),nullable=False),
        sa.Column('currency',sa.String(3),nullable=False),
        sa.Column('rate',sa.Numeric(30,12),nullable=False),
        sa.Column('effective_at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('source',sa.String(80),nullable=False),
        sa.Column('id',sa.String(36),primary_key=True),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False),
        sa.UniqueConstraint('base_currency','currency','effective_at'),
        sa.CheckConstraint('rate > 0'))
    op.create_index('ix_fx_rate_lookup','fx_rates',['base_currency','currency','effective_at'])

def downgrade():
    op.drop_table('fx_rates')
