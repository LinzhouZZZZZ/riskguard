"""Lead high-volume lookup indexes with the organisation boundary."""
from alembic import op

revision='0007'
down_revision='0006'
branch_labels=None
depends_on=None

INDEXES=[
    ('ix_event_customer_time','events',['organisation_id','customer_id','occurred_at'],['customer_id','occurred_at']),
    ('ix_event_device_time','events',['organisation_id','device_id','occurred_at'],['device_id','occurred_at']),
    ('ix_event_ip_time','events',['organisation_id','ip_address','occurred_at'],['ip_address','occurred_at']),
    ('ix_fx_rate_lookup','fx_rates',['organisation_id','base_currency','currency','effective_at'],['base_currency','currency','effective_at']),
]

def upgrade():
    for name,table,columns,_ in INDEXES:
        op.drop_index(name,table_name=table)
        op.create_index(name,table,columns)

def downgrade():
    for name,table,_,columns in INDEXES:
        op.drop_index(name,table_name=table)
        op.create_index(name,table,columns)
