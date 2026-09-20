"""Named operators, revocable sessions, investigation history and backtests."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision='0002'
down_revision='0001'
branch_labels=None
depends_on=None

def record_columns():
    return [sa.Column('id',sa.String(36),primary_key=True),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False)]

def upgrade():
    op.create_table('users',*record_columns(),sa.Column('username',sa.String(80),nullable=False,unique=True),
        sa.Column('display_name',sa.String(100),nullable=False),sa.Column('password_hash',sa.String(512),nullable=False),
        sa.Column('role',sa.String(16),nullable=False),sa.Column('enabled',sa.Boolean(),nullable=False),
        sa.CheckConstraint("role IN ('ADMIN','MANAGER','ANALYST')"))
    op.create_table('user_sessions',sa.Column('token_hash',sa.String(64),primary_key=True),
        sa.Column('user_id',sa.String(36),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('expires_at',sa.DateTime(timezone=True),nullable=False),sa.Column('revoked',sa.Boolean(),nullable=False))
    op.create_index('ix_user_sessions_user_id','user_sessions',['user_id'])
    op.add_column('cases',sa.Column('assigned_to',sa.String(36),sa.ForeignKey('users.id')))
    op.add_column('cases',sa.Column('priority',sa.String(12),nullable=False,server_default='NORMAL'))
    op.add_column('cases',sa.Column('revision',sa.Integer(),nullable=False,server_default='1'))
    op.create_table('case_activities',*record_columns(),sa.Column('case_id',sa.String(36),sa.ForeignKey('cases.id'),nullable=False),
        sa.Column('actor_id',sa.String(36),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('action',sa.String(32),nullable=False),sa.Column('detail',JSONB(),nullable=False))
    op.create_index('ix_case_activities_case_id','case_activities',['case_id'])
    op.create_table('backtest_runs',*record_columns(),sa.Column('strategy_id',sa.String(36),sa.ForeignKey('strategy_versions.id'),nullable=False),
        sa.Column('actor_id',sa.String(36),sa.ForeignKey('users.id'),nullable=False),sa.Column('start_at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('end_at',sa.DateTime(timezone=True),nullable=False),sa.Column('result',JSONB(),nullable=False))

def downgrade():
    op.drop_table('backtest_runs')
    op.drop_table('case_activities')
    for column in ['assigned_to','priority','revision']:op.drop_column('cases',column)
    op.drop_table('user_sessions')
    op.drop_table('users')
