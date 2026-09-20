"""Organisation ownership and PostgreSQL row-level isolation foundation."""
from alembic import op
import sqlalchemy as sa
revision='0005'
down_revision='0004'
branch_labels=None
depends_on=None
DEFAULT='00000000-0000-0000-0000-000000000001'

TENANT_TABLES=['customers','events','rule_versions','strategy_versions','decisions','cases','list_entries','fx_rates',
 'audit_logs','users','case_activities','backtest_runs','fraud_labels','action_outbox']

def upgrade():
    op.create_table('organisations',sa.Column('id',sa.String(36),primary_key=True),sa.Column('slug',sa.String(80),nullable=False,unique=True),
        sa.Column('name',sa.String(120),nullable=False),sa.Column('enabled',sa.Boolean(),nullable=False),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False))
    op.execute(sa.text("INSERT INTO organisations(id,slug,name,enabled,created_at) VALUES (:id,'default','RiskGuard Workspace',true,now())").bindparams(id=DEFAULT))
    for table in TENANT_TABLES:
        op.add_column(table,sa.Column('organisation_id',sa.String(36),sa.ForeignKey('organisations.id'),nullable=False,server_default=DEFAULT))
        op.create_index(f'ix_{table}_organisation_id',table,['organisation_id'])
    op.drop_constraint('events_customer_id_fkey','events',type_='foreignkey')
    op.drop_constraint('customers_pkey','customers',type_='primary')
    op.create_primary_key('customers_pkey','customers',['organisation_id','id'])
    op.create_foreign_key('fk_events_org_customer','events','customers',['organisation_id','customer_id'],['organisation_id','id'])
    op.drop_constraint('events_external_id_key','events',type_='unique')
    op.create_unique_constraint('uq_event_org_external','events',['organisation_id','external_id'])
    op.drop_constraint('rule_versions_key_version_key','rule_versions',type_='unique')
    op.create_unique_constraint('uq_rule_org_key_version','rule_versions',['organisation_id','key','version'])
    op.drop_constraint('strategy_versions_key_version_key','strategy_versions',type_='unique')
    op.create_unique_constraint('uq_strategy_org_key_version','strategy_versions',['organisation_id','key','version'])
    op.drop_index('uq_active_strategy_event',table_name='strategy_versions')
    op.create_index('uq_active_strategy_event','strategy_versions',['organisation_id','event_type'],unique=True,
                    postgresql_where=sa.text("status = 'ACTIVE'"))
    op.drop_constraint('list_entries_entity_type_value_key','list_entries',type_='unique')
    op.create_unique_constraint('uq_list_org_entity_value','list_entries',['organisation_id','entity_type','value'])
    op.drop_constraint('fx_rates_base_currency_currency_effective_at_key','fx_rates',type_='unique')
    op.create_unique_constraint('uq_fx_org_pair_time','fx_rates',['organisation_id','base_currency','currency','effective_at'])
    for table in TENANT_TABLES:
        op.execute(f'ALTER TABLE {table} ENABLE ROW LEVEL SECURITY')
        op.execute(f"CREATE POLICY {table}_organisation_isolation ON {table} USING (organisation_id = current_setting('app.current_organisation', true)) WITH CHECK (organisation_id = current_setting('app.current_organisation', true))")

def downgrade():
    op.drop_constraint('fk_events_org_customer','events',type_='foreignkey')
    op.drop_constraint('customers_pkey','customers',type_='primary')
    op.create_primary_key('customers_pkey','customers',['id'])
    op.create_foreign_key('events_customer_id_fkey','events','customers',['customer_id'],['id'])
    for table in TENANT_TABLES:
        op.execute(f'DROP POLICY IF EXISTS {table}_organisation_isolation ON {table}')
        op.drop_index(f'ix_{table}_organisation_id',table_name=table)
    op.drop_constraint('uq_event_org_external','events',type_='unique');op.create_unique_constraint('events_external_id_key','events',['external_id'])
    op.drop_constraint('uq_rule_org_key_version','rule_versions',type_='unique');op.create_unique_constraint('rule_versions_key_version_key','rule_versions',['key','version'])
    op.drop_constraint('uq_strategy_org_key_version','strategy_versions',type_='unique');op.create_unique_constraint('strategy_versions_key_version_key','strategy_versions',['key','version'])
    op.drop_index('uq_active_strategy_event',table_name='strategy_versions');op.create_index('uq_active_strategy_event','strategy_versions',['event_type'],unique=True,postgresql_where=sa.text("status = 'ACTIVE'"))
    op.drop_constraint('uq_list_org_entity_value','list_entries',type_='unique');op.create_unique_constraint('list_entries_entity_type_value_key','list_entries',['entity_type','value'])
    op.drop_constraint('uq_fx_org_pair_time','fx_rates',type_='unique');op.create_unique_constraint('fx_rates_base_currency_currency_effective_at_key','fx_rates',['base_currency','currency','effective_at'])
    for table in TENANT_TABLES:op.drop_column(table,'organisation_id')
    op.drop_table('organisations')
