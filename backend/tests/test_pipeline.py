import os
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker
from app.db import make_engine
from app.main import app, session_dependency
from app.models import (ActionOutbox, Base, Event, Decision, RiskCase,
                        FeatureSnapshot, Strategy, User, now)
from app.seed import seed
from app.security import hash_password,issue_session,attempts
TEST_PASSWORD="Test-password-123!"
TEST_HASH=hash_password(TEST_PASSWORD)

@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('RISKGUARD_API_KEY', 'test-key')
    engine = make_engine(os.getenv('TEST_DATABASE_URL', f'sqlite:///{tmp_path}/test.db'))
    # TEST_DATABASE_URL must point at a disposable test database.
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory.begin() as session:
        seed(session)
        user=User(username="admin",display_name="Test Admin",role="ADMIN",password_hash=TEST_HASH)
        session.add(user);session.flush()
        token=issue_session(session,user)
    attempts.clear()
    def override():
        from fastapi import HTTPException
        from sqlalchemy.exc import IntegrityError
        with factory() as session:
            try:
                with session.begin():
                    yield session
            except IntegrityError:
                raise HTTPException(409, 'constraint violation')
    app.dependency_overrides[session_dependency] = override
    with TestClient(app, headers={'Authorization':'Bearer '+token}) as c:
        c.factory = factory
        c.dialect = engine.dialect.name
        yield c
    app.dependency_overrides.clear()
    engine.dispose()

def event(id='e1', kind='PAYMENT_CREATED', **changes):
    body = {'event_id':id, 'event_type':kind, 'customer_id':'demo-customer',
            'timestamp':datetime.now(timezone.utc).isoformat(), 'device_id':'d1',
            'ip_address':'192.0.2.1', 'country':'AU',
            'payload':{'amount':'10.00','currency':'AUD'} if kind.startswith('PAYMENT') else {'success':True} if kind == 'LOGIN_ATTEMPT' else {}}
    body.update(changes)
    return body

def submit(client, body):
    result = client.post('/api/events', json=body)
    assert result.status_code == 200, result.text
    return result.json()

def test_allow_and_idempotency(client):
    body = event()
    first = submit(client, body)
    assert first['outcome'] == 'ALLOW'
    assert submit(client, body) == first
    assert first['features']['transaction_count_10m'] == 1
    body['payload']['amount'] = '20.00'
    assert client.post('/api/events', json=body).status_code == 409
    with client.factory() as s:
        for model in [Event, Decision, FeatureSnapshot, ActionOutbox]:
            assert s.scalar(select(func.count()).select_from(model)) == 1

def test_organisation_boundary_and_reused_business_ids(client):
    first=submit(client,event('shared-event'))
    organisation_id='00000000-0000-0000-0000-000000000002'
    with client.factory.begin() as session:
        seed(session,organisation_id,'second','Second Merchant')
        user=User(organisation_id=organisation_id,username='second-admin',display_name='Second Admin',role='ADMIN',password_hash=TEST_HASH)
        session.add(user);session.flush()
        second_headers={'Authorization':'Bearer '+issue_session(session,user)}
    second=client.post('/api/events',json=event('shared-event',payload={'amount':'11','currency':'AUD'}),headers=second_headers)
    assert second.status_code==200 and second.json()['outcome']=='ALLOW'
    assert second.json()['decision_id']!=first['decision_id']
    assert client.get('/api/events/shared-event').json()['decision']['decision_id']==first['decision_id']
    assert client.get('/api/events/shared-event',headers=second_headers).json()['decision']['decision_id']==second.json()['decision_id']
    assert client.get('/api/console/overview').json()['total']==1
    assert client.get('/api/console/overview',headers=second_headers).json()['total']==1
    assert client.get('/api/me',headers=second_headers).json()['organisation']['name']=='Second Merchant'

def test_review_case_and_feedback(client):
    result = submit(client, event(payload={'amount':'4500.00','currency':'AUD'}))
    assert result['outcome'] == 'REVIEW' and result['score'] == 40
    case_id = result['case_id']
    assert case_id
    url = f'/api/cases/{case_id}/resolve'
    assert client.post(url, json={'resolution':'FALSE_POSITIVE','reason':' '}).status_code == 422
    assert client.post(url, json={'resolution':'FALSE_POSITIVE','reason':'Verified with customer'}).status_code == 200
    assert client.post(url, json={'resolution':'APPROVED','reason':'Again'}).status_code == 409
    assert client.get('/api/events/e1').json()['decision']['outcome'] == 'REVIEW'

def test_hard_block_overrides_score_and_actions(client):
    assert client.post('/api/lists/entries', json={'entity_type':'device','value':'d1','reason':'confirmed fraud'}).status_code == 201
    result = submit(client, event(kind='LOGIN_ATTEMPT', country='SG'))
    assert result['outcome'] == 'BLOCK' and result['score'] == 0 and result['actions'] == []
    assert sum(e['matched'] for e in result['evaluations']) >= 2

def test_failed_login_velocity(client):
    for i in range(5):
        result = submit(client, event(str(i), 'LOGIN_ATTEMPT', payload={'success':False}))
    assert result['features']['failed_login_count_10m'] == 5
    assert result['outcome'] == 'REQUIRE_MFA'

def test_event_time_and_currency(client):
    t = datetime.now(timezone.utc) - timedelta(minutes=1)
    submit(client, event('future-history', timestamp=(t+timedelta(seconds=30)).isoformat(), payload={'amount':'900.00','currency':'AUD'}))
    submit(client, event('other-currency', timestamp=(t-timedelta(seconds=1)).isoformat(), payload={'amount':'800.00','currency':'USD'}))
    result = submit(client, event('late', timestamp=t.isoformat()))
    assert result['features']['customer_30d_average_amount'] is None
    assert result['features']['transaction_count_10m'] == 2

def test_versioned_fx_conversion_and_safe_review(client):
    timestamp=datetime.now(timezone.utc)-timedelta(minutes=1)
    response=client.post('/api/fx-rates',json={'base_currency':'AUD','currency':'JPY','rate':'0.0105',
        'effective_at':(timestamp-timedelta(hours=1)).isoformat(),'source':'TEST_FIXTURE'})
    assert response.status_code==201,response.text
    converted=submit(client,event('jpy',timestamp=timestamp.isoformat(),payload={'amount':'3000.00','currency':'JPY'}))
    assert converted['outcome']=='ALLOW'
    assert converted['features']['transaction_amount_base']=='31.500000'
    assert converted['features']['fx_rate_source']=='TEST_FIXTURE'
    missing=submit(client,event('nzd',timestamp=timestamp.isoformat(),payload={'amount':'10.00','currency':'NZD'}))
    assert missing['outcome']=='REVIEW' and missing['score']==0
    assert [x['rule'] for x in missing['evaluations'] if x['matched']]==['FX001']

def test_core_case_pack():
    from pathlib import Path
    from app.casepack import run_pack
    report=run_pack(Path(__file__).resolve().parents[2]/'evaluation'/'core_cases.json')
    assert report['failed']==0 and report['cases']>=9

def test_full_payment_scenario(client):
    for i in range(5):
        submit(client, event(str(i), payload={'amount':'650.00','currency':'AUD'}))
    result = submit(client, event('big', device_id='new-device', country='SG', payload={'amount':'4500.00','currency':'AUD'}))
    assert result['score'] == 100 and result['outcome'] == 'BLOCK'
    assert result['features']['transaction_count_10m'] == 6

def test_strategy_publication_and_pinned_evidence(client):
    first = submit(client, event('old'))
    rule = client.post('/api/rules', json={'key':'force-review','version':1,'event_type':'PAYMENT_CREATED','kind':'DECISION',
        'condition':{'feature':'transaction_amount','op':'>','value':0},'outcome':'REVIEW'}).json()
    strategy = client.post('/api/strategies', json={'key':'payment_created','version':2,'event_type':'PAYMENT_CREATED','rule_ids':[rule['id']]}).json()
    assert submit(client, event('draft'))['outcome'] == 'ALLOW'
    with client.factory.begin() as session:
        session.get(Strategy,strategy['id']).status='APPROVED'
    assert client.post(f"/api/strategies/{strategy['id']}/activate").status_code == 200
    assert submit(client, event('new'))['outcome'] == 'REVIEW'
    assert client.get('/api/events/old').json()['decision'] == first
    old_id = first['strategy']['id']
    assert client.post(f'/api/strategies/{old_id}/activate').status_code == 200
    assert submit(client, event('rollback'))['outcome'] == 'ALLOW'

@pytest.mark.parametrize('change', [
    {'event_type':'UNKNOWN'}, {'timestamp':'2026-01-01T00:00:00'},
    {'payload':{'amount':-1,'currency':'AUD'}}, {'payload':{'amount':'NaN','currency':'AUD'}},
    {'payload':{'amount':'1.001','currency':'AUD'}}, {'customer_id':'unknown'},
])
def test_reject_invalid_events(client, change):
    assert client.post('/api/events', json=event(**change)).status_code == 422
    with client.factory() as s:
        assert s.scalar(select(func.count()).select_from(Event)) == 0

def test_missing_strategy_rolls_back(client):
    from app.models import Strategy
    with client.factory.begin() as s:
        for strategy in s.scalars(select(Strategy)):
            strategy.status = 'DISABLED'
    assert client.post('/api/events', json=event()).status_code == 409
    with client.factory() as s:
        assert s.scalar(select(func.count()).select_from(Event)) == 0

def test_auth_and_invalid_dsl(client):
    assert client.get('/api/events', headers={'X-API-Key':'wrong'}).status_code == 401
    rule = {'key':'bad','version':1,'event_type':'PAYMENT_CREATED','kind':'SCORE','weight':20,
            'condition':{'feature':'transaction_amount','op':'>','value':'not numeric'}}
    assert client.post('/api/rules', json=rule).status_code == 422

def test_atomic_rollback_on_engine_failure(client, monkeypatch):
    from app import service
    def fail(*args):
        raise RuntimeError('injected evaluation failure')
    monkeypatch.setattr(service, 'decide', fail)
    with pytest.raises(RuntimeError, match='injected'):
        client.post('/api/events', json=event())
    with client.factory() as s:
        for model in [Event, Decision, FeatureSnapshot, RiskCase]:
            assert s.scalar(select(func.count()).select_from(model)) == 0

def test_expired_list_and_absent_device(client):
    client.post('/api/lists/entries', json={'entity_type':'customer','value':'demo-customer','reason':'expired',
                'expires_at':(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()})
    result = submit(client, event(device_id=None, country=None))
    assert result['outcome'] == 'ALLOW'
    assert result['features']['is_new_device'] is None
    assert result['features']['customer_blacklisted'] is False

def test_exact_window_boundary(client):
    t = datetime.now(timezone.utc)-timedelta(seconds=1)
    submit(client, event('outside', timestamp=(t-timedelta(minutes=10,microseconds=1)).isoformat()))
    submit(client, event('boundary', timestamp=(t-timedelta(minutes=10)).isoformat()))
    result = submit(client, event('current', timestamp=t.isoformat()))
    assert result['features']['transaction_count_10m'] == 2

def test_shared_device_and_registration_ip(client):
    profile = {'id':'second','country':'AU','registered_at':(datetime.now(timezone.utc)-timedelta(days=1)).isoformat()}
    assert client.post('/api/customers', json=profile).status_code == 201
    submit(client, event('first', 'USER_REGISTERED'))
    result = submit(client, event('second', 'USER_REGISTERED', customer_id='second'))
    assert result['features']['device_account_count'] == 2
    assert result['features']['registration_count_ip_1h'] == 2

@pytest.mark.parametrize('kind,outcome', [('USER_REGISTERED','ALLOW'),('COUPON_CLAIMED','ALLOW'),('PASSWORD_RESET','CHALLENGE'),('PAYMENT_FAILED','ALLOW')])
def test_other_business_events(client, kind, outcome):
    assert submit(client, event(kind=kind))['outcome'] == outcome

def test_postgres_concurrent_ingestion(client):
    if client.dialect != 'postgresql':
        pytest.skip('PostgreSQL advisory-lock integration test')
    bodies = [event(str(i)) for i in range(8)]
    # Same timestamp guarantees event-time windows include all serialised writes.
    for body in bodies:
        body['timestamp'] = bodies[0]['timestamp']
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda b: submit(client, b), bodies))
    assert sorted(r['features']['transaction_count_10m'] for r in results) == list(range(1,9))
    with ThreadPoolExecutor(max_workers=4) as pool:
        repeats = list(pool.map(lambda _: submit(client, bodies[0]), range(4)))
    assert len({r['decision_id'] for r in repeats}) == 1
