"""Feedback labels, reliable decision delivery and governed strategy approval."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision='0004'
down_revision='0003'
branch_labels=None
depends_on=None

def record_columns():
    return [sa.Column('id',sa.String(36),primary_key=True),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False)]

def upgrade():
    op.drop_constraint('strategy_versions_status_check','strategy_versions',type_='check')
    op.create_check_constraint('strategy_versions_status_check','strategy_versions',
        "status IN ('DRAFT','TESTING','APPROVAL_PENDING','APPROVED','ACTIVE','DISABLED','ARCHIVED')")
    op.add_column('strategy_versions',sa.Column('requested_by',sa.String(36),sa.ForeignKey('users.id')))
    op.add_column('strategy_versions',sa.Column('requested_at',sa.DateTime(timezone=True)))
    op.add_column('strategy_versions',sa.Column('approved_by',sa.String(36),sa.ForeignKey('users.id')))
    op.add_column('strategy_versions',sa.Column('approved_at',sa.DateTime(timezone=True)))
    op.add_column('strategy_versions',sa.Column('approval_note',sa.String(1000)))
    op.create_table('fraud_labels',*record_columns(),sa.Column('event_id',sa.String(36),sa.ForeignKey('events.id'),nullable=False,unique=True),
        sa.Column('label',sa.String(16),nullable=False),sa.Column('source',sa.String(32),nullable=False),
        sa.Column('observed_at',sa.DateTime(timezone=True),nullable=False),sa.Column('actor_id',sa.String(36),sa.ForeignKey('users.id')),
        sa.Column('loss_amount_base',sa.Numeric(30,6)),sa.Column('reason',sa.String(2000),nullable=False),
        sa.CheckConstraint("label IN ('FRAUD','LEGITIMATE')"),
        sa.CheckConstraint("source IN ('CASE','CHARGEBACK','CUSTOMER_REPORT','MANUAL','IMPORT')"),
        sa.CheckConstraint('loss_amount_base IS NULL OR loss_amount_base >= 0'))
    op.create_index('ix_fraud_label_observed','fraud_labels',['observed_at'])
    op.create_table('action_outbox',*record_columns(),sa.Column('decision_id',sa.String(36),sa.ForeignKey('decisions.id'),nullable=False,unique=True),
        sa.Column('event_key',sa.String(128),nullable=False,unique=True),sa.Column('status',sa.String(16),nullable=False),
        sa.Column('payload',JSONB(),nullable=False),sa.Column('attempts',sa.Integer(),nullable=False),
        sa.Column('next_attempt_at',sa.DateTime(timezone=True),nullable=False),sa.Column('delivered_at',sa.DateTime(timezone=True)),
        sa.Column('last_error',sa.String(1000)),sa.CheckConstraint("status IN ('PENDING','DELIVERED','FAILED')"),sa.CheckConstraint('attempts >= 0'))
    op.create_index('ix_action_outbox_delivery','action_outbox',['status','next_attempt_at'])

def downgrade():
    op.drop_table('action_outbox');op.drop_table('fraud_labels')
    for name in ['approval_note','approved_at','approved_by','requested_at','requested_by']:op.drop_column('strategy_versions',name)
    op.drop_constraint('strategy_versions_status_check','strategy_versions',type_='check')
    op.create_check_constraint('strategy_versions_status_check','strategy_versions',"status IN ('DRAFT','TESTING','ACTIVE','DISABLED','ARCHIVED')")
