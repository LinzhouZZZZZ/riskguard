"""Initial PostgreSQL schema, frozen independently of future ORM changes."""
from pathlib import Path
from alembic import op

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    sql = Path(__file__).with_suffix('.sql').read_text(encoding='utf-8')
    for statement in sql.split(';'):
        if statement.strip():
            op.execute(statement)

def downgrade():
    for table in ['rule_evaluations','cases','decisions','strategy_rules','feature_snapshots',
                  'events','rule_versions','strategy_versions','feature_definitions','list_entries','audit_logs','customers']:
        op.drop_table(table)
