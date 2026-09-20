"""Explicit, idempotent development configuration; never auto-seeded on API startup."""
from datetime import timedelta
from sqlalchemy import select
from .db import Session
from .features import CATALOG
from .models import Customer, DEFAULT_ORGANISATION_ID, FeatureDefinition, Organisation, Rule, Strategy, StrategyRule, now
from .schemas import RuleIn
from .engine import validate_condition

def leaf(feature, op, value):
    return {'feature': feature, 'op': op, 'value': value}

def seed(session, organisation_id=DEFAULT_ORGANISATION_ID, slug='default', name='RiskGuard Workspace'):
    session.info['organisation_id']=organisation_id
    if not session.get(Organisation,organisation_id):
        session.add(Organisation(id=organisation_id,slug=slug,name=name))
        session.flush()
    for name, (kind, description) in CATALOG.items():
        if not session.get(FeatureDefinition, name):
            session.add(FeatureDefinition(name=name, data_type=kind, description=description))
    if not session.get(Customer, ('demo-customer',organisation_id)):
        session.add(Customer(id='demo-customer',organisation_id=organisation_id,country='AU',registered_at=now()-timedelta(days=90)))
    configurations = {
        'PAYMENT_CREATED': [
            ('FX001', 'DECISION', leaf('fx_conversion_status','!=','OK'),0,'REVIEW'),
            ('R001', 'SCORE', leaf('transaction_amount_base','>',3000),20,None),
            ('R002', 'SCORE', leaf('transaction_amount_base','>',{'feature':'customer_30d_average_amount_base','multiplier':3}),25,None),
            ('R003', 'SCORE', leaf('transaction_count_10m','>',5),20,None),
            ('R004', 'SCORE', {'all':[leaf('is_new_device','==',True),leaf('transaction_amount_base','>',1000)]},20,None),
            ('R005', 'SCORE', leaf('ip_country_match','==',False),15,None),
        ],
        'LOGIN_ATTEMPT': [
            ('L001','ACTION',leaf('failed_login_count_10m','>=',5),0,'REQUIRE_MFA'),
            ('L003','ACTION',{'all':[leaf('is_new_device','==',True),leaf('ip_country_match','==',False)]},0,'REQUIRE_MFA'),
        ],
        'USER_REGISTERED': [('G001','DECISION',leaf('registration_count_ip_1h','>',5),0,'REVIEW')],
        'COUPON_CLAIMED': [('C001','DECISION',leaf('coupon_claim_count_24h','>',3),0,'LIMIT')],
        'PAYMENT_FAILED': [('F001','DECISION',leaf('failed_payment_count_24h','>=',3),0,'REVIEW')],
        'PASSWORD_RESET': [('P001','ACTION',leaf('is_new_device','==',True),0,'CHALLENGE')],
    }
    for event_type, specs in configurations.items():
        key = event_type.lower()
        if session.scalar(select(Strategy).where(Strategy.organisation_id==organisation_id,Strategy.key == key, Strategy.version == 1)):
            continue
        specs = specs + [(f'{event_type}_{kind}_deny','DECISION',leaf(f'{kind}_blacklisted','==',True),0,'BLOCK') for kind in ('customer','device','ip')]
        strategy = Strategy(key=key,version=1,event_type=event_type,status='ACTIVE',organisation_id=organisation_id)
        session.add(strategy)
        session.flush()
        for name, kind, condition, weight, outcome in specs:
            body = RuleIn(key=name, version=1, event_type=event_type, kind=kind, condition=condition, weight=weight, outcome=outcome)
            validate_condition(condition)
            rule = Rule(**body.model_dump(),organisation_id=organisation_id)
            session.add(rule)
            session.flush()
            session.add(StrategyRule(strategy_id=strategy.id, rule_id=rule.id))

if __name__ == '__main__':
    with Session.begin() as session:
        seed(session)
    print('Development strategies and demo customer ready.')
