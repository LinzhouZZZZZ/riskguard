"""Immutable label history and dead-letter delivery state."""
from alembic import op
import sqlalchemy as sa

revision='0006'
down_revision='0005'
branch_labels=None
depends_on=None

def upgrade():
    op.add_column('fraud_labels',sa.Column('current_revision',sa.Integer(),nullable=False,server_default='1'))
    op.create_table('fraud_label_revisions',
        sa.Column('id',sa.String(36),primary_key=True),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('organisation_id',sa.String(36),sa.ForeignKey('organisations.id'),nullable=False),
        sa.Column('label_id',sa.String(36),sa.ForeignKey('fraud_labels.id'),nullable=False),
        sa.Column('event_id',sa.String(36),sa.ForeignKey('events.id'),nullable=False),
        sa.Column('revision',sa.Integer(),nullable=False),
        sa.Column('label',sa.String(16),nullable=False),
        sa.Column('source',sa.String(32),nullable=False),
        sa.Column('observed_at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('actor_id',sa.String(36),sa.ForeignKey('users.id')),
        sa.Column('loss_amount_base',sa.Numeric(30,6)),
        sa.Column('reason',sa.String(2000),nullable=False),
        sa.UniqueConstraint('label_id','revision'),
        sa.CheckConstraint("label IN ('FRAUD','LEGITIMATE')"),
        sa.CheckConstraint("source IN ('CASE','CHARGEBACK','CUSTOMER_REPORT','MANUAL','IMPORT')"),
        sa.CheckConstraint('loss_amount_base IS NULL OR loss_amount_base >= 0'))
    op.create_index('ix_fraud_label_revisions_organisation_id','fraud_label_revisions',['organisation_id'])
    op.execute("""INSERT INTO fraud_label_revisions
        (id,created_at,organisation_id,label_id,event_id,revision,label,source,observed_at,actor_id,loss_amount_base,reason)
        SELECT md5(id || '-1'),created_at,organisation_id,id,event_id,1,label,source,observed_at,actor_id,loss_amount_base,reason
        FROM fraud_labels""")
    op.execute('ALTER TABLE fraud_label_revisions ENABLE ROW LEVEL SECURITY')
    op.execute("CREATE POLICY fraud_label_revisions_organisation_isolation ON fraud_label_revisions USING (organisation_id = current_setting('app.current_organisation', true)) WITH CHECK (organisation_id = current_setting('app.current_organisation', true))")
    op.drop_constraint('action_outbox_status_check','action_outbox',type_='check')
    op.create_check_constraint('action_outbox_status_check','action_outbox',"status IN ('PENDING','DELIVERED','FAILED','DEAD')")

def downgrade():
    op.drop_constraint('action_outbox_status_check','action_outbox',type_='check')
    op.create_check_constraint('action_outbox_status_check','action_outbox',"status IN ('PENDING','DELIVERED','FAILED')")
    op.drop_table('fraud_label_revisions')
    op.drop_column('fraud_labels','current_revision')
