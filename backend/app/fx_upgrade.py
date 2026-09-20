"""Idempotently upgrade an existing payment strategy to normalized monetary features."""
from copy import deepcopy
from sqlalchemy import func, select
from .db import Session
from .features import BASE_CURRENCY
from .models import DEFAULT_ORGANISATION_ID, Rule, Strategy, StrategyRule
from .service import audit, lock_pipeline

FEATURE_MAP={
    'transaction_amount':'transaction_amount_base',
    'customer_30d_average_amount':'customer_30d_average_amount_base',
}

def normalized(node):
    value=deepcopy(node)
    if isinstance(value,dict):
        for key,item in list(value.items()):
            if key=='feature' and isinstance(item,str):value[key]=FEATURE_MAP.get(item,item)
            else:value[key]=normalized(item)
    elif isinstance(value,list):
        value=[normalized(item) for item in value]
    return value

def upgrade(session, organisation_id=DEFAULT_ORGANISATION_ID):
    session.info['organisation_id']=organisation_id
    lock_pipeline(session)
    source=session.scalar(select(Strategy).where(
        Strategy.organisation_id==organisation_id,Strategy.event_type=='PAYMENT_CREATED',Strategy.status=='ACTIVE'))
    if not source:return None
    originals=list(session.scalars(select(Rule).join(StrategyRule,StrategyRule.rule_id==Rule.id).where(
        StrategyRule.strategy_id==source.id).order_by(Rule.priority,Rule.key)))
    if any(r.key=='FX001' for r in originals) and all(
        'transaction_amount_base' in str(r.condition) for r in originals if r.key in ('R001','R002','R004')):
        return None
    selected=[]
    for old in originals:
        condition=normalized(old.condition)
        if condition==old.condition:
            selected.append(old.id);continue
        version=(session.scalar(select(func.max(Rule.version)).where(Rule.organisation_id==organisation_id,Rule.key==old.key)) or 0)+1
        rule=Rule(key=old.key,version=version,event_type=old.event_type,kind=old.kind,
                  condition=condition,weight=old.weight,outcome=old.outcome,priority=old.priority,
                  organisation_id=organisation_id)
        session.add(rule);session.flush();selected.append(rule.id)
    fx_version=(session.scalar(select(func.max(Rule.version)).where(Rule.organisation_id==organisation_id,Rule.key=='FX001')) or 0)+1
    fx_rule=Rule(key='FX001',version=fx_version,event_type='PAYMENT_CREATED',kind='DECISION',
                 condition={'feature':'fx_conversion_status','op':'!=','value':'OK'},weight=0,outcome='REVIEW',priority=0,
                 organisation_id=organisation_id)
    session.add(fx_rule);session.flush();selected.append(fx_rule.id)
    version=(session.scalar(select(func.max(Strategy.version)).where(Strategy.organisation_id==organisation_id,Strategy.key==source.key)) or 0)+1
    source.status='DISABLED';session.flush()
    strategy=Strategy(key=source.key,version=version,event_type=source.event_type,status='ACTIVE',
                      review_threshold=source.review_threshold,block_threshold=source.block_threshold,
                      organisation_id=organisation_id)
    session.add(strategy);session.flush()
    session.add_all(StrategyRule(strategy_id=strategy.id,rule_id=rule_id) for rule_id in selected)
    audit(session,'migration','MIGRATE_FX_STRATEGY',strategy.id,
          {'source_strategy_id':source.id,'version':version,'base_currency':BASE_CURRENCY})
    return strategy

if __name__=='__main__':
    with Session.begin() as session:
        strategy=upgrade(session)
    print(f'Activated normalized payment strategy v{strategy.version}.' if strategy else 'Payment strategy already uses normalized monetary features.')
