from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
import pytest
from sqlalchemy import select,func
from test_pipeline import client,event,submit,TEST_PASSWORD,TEST_HASH
from app.models import (DEFAULT_ORGANISATION_ID,User,UserSession,Event,Decision,RiskCase,BacktestRun,
    FraudLabel,ActionOutbox,IntegrationCredential,Strategy,WebhookEndpoint,now)
from app.security import hash_api_key, issue_session

def operator(client,name,role):
    with client.factory.begin() as s:
        user=User(username=name,display_name=name.title(),role=role,password_hash=TEST_HASH)
        s.add(user);s.flush()
        return user.id,{'Authorization':'Bearer '+issue_session(s,user)}

def test_role_boundaries_and_integration_key(client):
    _,analyst=operator(client,'investigator','ANALYST')
    _,manager=operator(client,'manager','MANAGER')
    strategy=client.get('/api/console/strategies').json()[0]
    assert client.get('/api/users',headers=analyst).status_code==403
    assert client.get('/api/users',headers=manager).status_code==403
    assert client.post('/api/rules',json={},headers=analyst).status_code==403
    assert client.post('/api/console/strategies/'+strategy['id']+'/revise',json={},headers=analyst).status_code==403
    assert client.post('/api/backtests',json={},headers=analyst).status_code==403
    assert client.post('/api/fx-rates',json={},headers=analyst).status_code==403
    assert client.post('/api/strategies/'+strategy['id']+'/activate',headers=manager).status_code==403
    body={k:strategy[k] for k in ['review_threshold','block_threshold']}
    body['rules']=[{k:r[k] for k in ['id','condition','weight','outcome']} for r in strategy['rules']]
    assert client.post('/api/console/strategies/'+strategy['id']+'/revise',json=body,headers=manager).status_code==201
    assert client.get('/api/backtests',headers=analyst).status_code==200
    key={'X-API-Key':'test-key'}
    assert client.post('/api/events',json=event(),headers=key).status_code==200
    for url in ['/api/users','/api/console/overview','/api/cases','/api/me']:
        assert client.get(url,headers=key).status_code==403
    assert client.get('/api/integrations',headers=analyst).status_code==403
    assert client.post('/api/strategies/'+strategy['id']+'/activate',headers=key).status_code==403

def test_revoked_database_credential_cannot_fall_back_to_legacy_environment_key(client):
    with client.factory.begin() as session:
        session.add(IntegrationCredential(name='Revoked legacy key',key_prefix='test-key',
            key_hash=hash_api_key('test-key'),enabled=False))
    assert client.post('/api/events',json=event('revoked-legacy-key'),headers={'X-API-Key':'test-key'}).status_code==401

def test_account_lifecycle_and_session_revocation(client):
    response=client.post('/api/users',json={'username':'New.User','display_name':'New User','password':TEST_PASSWORD,'role':'ANALYST'})
    assert response.status_code==201,response.text
    user=response.json();assert user['username']=='new.user' and 'password_hash' not in user
    with client.factory.begin() as s:
        u=s.get(User,user['id']);assert u.password_hash.startswith('$argon2id$')
        headers={'Authorization':'Bearer '+issue_session(s,u)}
    assert client.get('/api/me',headers=headers).status_code==200
    assert client.post('/api/users/'+user['id']+'/revoke-sessions').status_code==200
    assert client.get('/api/me',headers=headers).status_code==401
    with client.factory.begin() as s:headers={'Authorization':'Bearer '+issue_session(s,s.get(User,user['id']))}
    assert client.patch('/api/users/'+user['id'],json={'role':'MANAGER','enabled':False}).status_code==200
    assert client.get('/api/me',headers=headers).status_code==401
    assert client.post('/api/console/session',json={'username':user['username'],'password':TEST_PASSWORD}).status_code==401
    me=client.get('/api/me').json()
    assert client.patch('/api/users/'+me['id'],json={'role':'ANALYST','enabled':True}).status_code==409

def test_logout_revokes_replayed_cookie_and_login_throttle(client):
    client.headers.pop('Authorization')
    assert client.post('/api/console/session',json={'username':'admin','password':TEST_PASSWORD}).status_code==200
    token=client.cookies.get('riskguard_session')
    assert client.delete('/api/console/session',headers={'Origin':'http://testserver'}).status_code==200
    assert client.get('/api/me',headers={'Authorization':'Bearer '+token}).status_code==401
    for _ in range(9):assert client.post('/api/console/session',json={'username':'admin','password':'wrong'}).status_code==401
    assert client.post('/api/console/session',json={'username':'admin','password':TEST_PASSWORD}).status_code==429

def test_case_assignment_investigation_escalation_and_feedback(client):
    aid,analyst=operator(client,'analyst','ANALYST');mid,manager=operator(client,'manager','MANAGER')
    _,other=operator(client,'other','ANALYST')
    decision=submit(client,event(payload={'amount':'4500','currency':'AUD'}))
    path='/api/cases/'+decision['case_id']
    def command(action,rev,headers=None,**extra):
        return client.post(path+'/'+action,json={'expected_revision':rev,'reason':'Verified evidence',**extra},headers=headers)
    assert command('comments',1,analyst).status_code==403
    assert command('assign',1,analyst,assigned_to=mid).status_code==403
    assert command('assign',1,analyst,assigned_to=aid).status_code==200
    assert client.get('/api/console/cases?mine=true',headers=analyst).json()['total']==1
    assert client.get('/api/console/cases?mine=true',headers=other).json()['total']==0
    assert command('comments',1,analyst).status_code==409
    assert command('comments',2,other).status_code==403
    assert command('start',2,analyst).json()['status']=='IN_REVIEW'
    assert command('comments',3,analyst).status_code==201
    assert command('escalate',4,analyst,assigned_to=aid).status_code==422
    result=command('escalate',4,analyst,assigned_to=mid)
    assert result.status_code==200 and result.json()['priority']=='HIGH'
    assert command('comments',5,analyst).status_code==403
    assert command('resolve',5,manager,resolution='FALSE_POSITIVE').status_code==200
    assert command('comments',6,manager).status_code==409
    case=client.get(path).json()
    assert case['case']['revision']==6 and len(case['history'])==5
    assert [h['username'] for h in case['history']]==['analyst']*4+['manager']
    assert case['decision']['outcome']=='REVIEW'
    assert client.get('/api/console/overview').json()['pending_cases']==0
    metrics=client.get('/api/labels/metrics').json()
    assert metrics['labelled']==1 and metrics['legitimate']==1 and metrics['false_positive_high_risk']==1
    with client.factory() as session:
        assert session.scalar(select(FraudLabel)).source=='CASE'

def test_parallel_case_claims_only_one_wins(client):
    if client.dialect!='postgresql':pytest.skip('PostgreSQL row lock semantics')
    aid,a=operator(client,'first','ANALYST');bid,b=operator(client,'second','ANALYST')
    result=submit(client,event(payload={'amount':'4500','currency':'AUD'}))
    def claim(pair):
        id,headers=pair
        return client.post('/api/cases/'+result['case_id']+'/assign',headers=headers,json={'assigned_to':id,'expected_revision':1,'reason':'Claiming for investigation'}).status_code
    with ThreadPoolExecutor(2) as pool:statuses=list(pool.map(claim,[(aid,a),(bid,b)]))
    assert sorted(statuses)==[200,409]

def test_backtesting_saved_features_and_no_business_side_effects(client):
    _,manager=operator(client,'manager','MANAGER')
    submit(client,event('normal'))
    submit(client,event('review',payload={'amount':'4500','currency':'AUD'}))
    # Current blacklist changes must not leak into the old feature snapshots.
    assert client.post('/api/lists/entries',json={'entity_type':'device','value':'d1','reason':'New knowledge'}).status_code==201
    source=next(s for s in client.get('/api/console/strategies').json() if s['event_type']=='PAYMENT_CREATED')
    body={k:source[k] for k in ['review_threshold','block_threshold']}
    body['review_threshold']=50
    body['rules']=[{k:r[k] for k in ['id','condition','weight','outcome']} for r in source['rules']]
    draft=client.post('/api/console/strategies/'+source['id']+'/revise',json=body).json()
    def counts():
        with client.factory() as s:return [s.scalar(select(func.count()).select_from(m)) for m in [Event,Decision,RiskCase]]
    before=counts()
    payload={'strategy_id':draft['id'],'start_at':(now()-timedelta(days=1)).isoformat(),'end_at':(now()+timedelta(days=1)).isoformat()}
    response=client.post('/api/backtests',json=payload,headers=manager)
    assert response.status_code==201,response.text
    run=response.json();r=run['result']
    assert r['total']==2 and r['changed']==1 and r['candidate']=={'ALLOW':2}
    assert r['original']=={'ALLOW':1,'REVIEW':1} and r['method']=='SAVED_FEATURE_SNAPSHOTS'
    assert all(e['feature_versions'] for e in r['events'])
    assert counts()==before
    assert client.get('/api/backtests/'+run['id']).json()['result']==r
    assert client.get('/api/backtests').json()[0]['actor']=='Manager'
    payload['start_at']=payload['end_at']
    assert client.post('/api/backtests',json=payload).status_code==422
    payload['end_at']=(now()+timedelta(days=2)).isoformat()
    assert client.post('/api/backtests',json=payload).status_code==422

def test_two_person_strategy_approval_requires_backtest(client):
    _,manager=operator(client,'approver-requester','MANAGER')
    submit(client,event('approval-sample'))
    source=next(s for s in client.get('/api/console/strategies').json() if s['event_type']=='PAYMENT_CREATED' and s['status']=='ACTIVE')
    body={k:source[k] for k in ['review_threshold','block_threshold']}
    body['rules']=[{k:r[k] for k in ['id','condition','weight','outcome']} for r in source['rules']]
    draft=client.post('/api/console/strategies/'+source['id']+'/revise',json=body,headers=manager).json()
    note={'reason':'Reviewed expected impact and control evidence'}
    assert client.post('/api/strategies/'+draft['id']+'/request-approval',json=note,headers=manager).status_code==409
    run={'strategy_id':draft['id'],'start_at':(now()-timedelta(days=1)).isoformat(),'end_at':(now()+timedelta(days=1)).isoformat()}
    assert client.post('/api/backtests',json=run,headers=manager).status_code==201
    assert client.post('/api/strategies/'+draft['id']+'/request-approval',json=note,headers=manager).status_code==200
    assert client.post('/api/strategies/'+draft['id']+'/approve',json=note,headers=manager).status_code==403
    rejected=client.post('/api/strategies/'+draft['id']+'/reject',json={'reason':'Clarify the release rationale'}).json()
    assert rejected['status']=='DRAFT' and 'Rejection:' in rejected['approval_note']
    assert client.post('/api/strategies/'+draft['id']+'/request-approval',json=note,headers=manager).status_code==200
    assert client.post('/api/strategies/'+draft['id']+'/approve',json=note).json()['status']=='APPROVED'
    assert client.post('/api/strategies/'+draft['id']+'/activate').json()['status']=='ACTIVE'

def test_manual_labels_and_signed_outbox_delivery(client,monkeypatch):
    result=submit(client,event('label-and-deliver'))
    label={'label':'FRAUD','source':'CHARGEBACK','observed_at':now().isoformat(),
           'loss_amount_base':'12.50','reason':'Confirmed issuer chargeback'}
    assert client.post('/api/events/label-and-deliver/label',json=label).status_code==200
    label.update(label='LEGITIMATE',source='MANUAL',loss_amount_base=None,reason='Issuer reversed the chargeback')
    assert client.post('/api/events/label-and-deliver/label',json=label).json()['current_revision']==2
    history=client.get('/api/events/label-and-deliver/label-history').json()
    assert [row['revision'] for row in history]==[2,1]
    metrics=client.get('/api/labels/metrics').json()
    assert metrics['legitimate']==1 and metrics['fraud']==0
    monkeypatch.setenv('RISKGUARD_WEBHOOK_URL','https://receiver.example/risk')
    monkeypatch.setenv('RISKGUARD_WEBHOOK_SECRET','test-secret')
    captured={}
    class Response:
        def raise_for_status(self):return None
    class Receiver:
        def post(self,url,content,headers):captured.update(url=url,content=content,headers=headers);return Response()
    from app.outbox import dispatch
    with client.factory.begin() as session:
        report=dispatch(session,client=Receiver())
    assert report=={'delivered':1,'failed':0,'selected':1}
    assert captured['headers']['X-RiskGuard-Event'].startswith('decision:')
    assert captured['headers']['X-RiskGuard-Signature'].startswith('sha256=')
    with client.factory() as session:
        row=session.scalar(select(ActionOutbox));assert row.status=='DELIVERED' and row.attempts==1
    with client.factory.begin() as session:
        assert dispatch(session,client=Receiver())['selected']==0

def test_delivery_dead_letter_retry_and_monitoring(client,monkeypatch):
    submit(client,event('dead-delivery'))
    monkeypatch.setenv('RISKGUARD_WEBHOOK_URL','https://receiver.example/risk')
    monkeypatch.setenv('RISKGUARD_WEBHOOK_SECRET','test-secret')
    monkeypatch.setenv('RISKGUARD_WEBHOOK_MAX_ATTEMPTS','1')
    class Receiver:
        def post(self,*args,**kwargs):raise RuntimeError('receiver unavailable')
    from app.outbox import dispatch
    with client.factory.begin() as session:
        report=dispatch(session,client=Receiver())
    assert report['failed']==1
    row=client.get('/api/outbox').json()[0]
    assert row['status']=='DEAD' and row['attempts']==1
    monitoring=client.get('/api/monitoring').json()
    assert monitoring['delivery']['DEAD']==1
    assert monitoring['alerts'][0]['code']=='DELIVERY_DEAD'
    assert client.post('/api/outbox/'+row['id']+'/retry').json()['status']=='PENDING'

def test_per_organisation_api_key_and_encrypted_webhook(client,monkeypatch):
    monkeypatch.setenv('RISKGUARD_MASTER_KEY','test-master-key-with-at-least-32-characters')
    created=client.post('/api/integrations/api-keys',json={'name':'Checkout production','expires_at':None})
    assert created.status_code==201,created.text
    key=created.json()['api_key'];assert key.startswith('rg_live_')
    assert client.post('/api/integrations/api-keys',json={'name':'Checkout production'}).status_code==409
    listing=client.get('/api/integrations').json()
    assert listing['api_keys'][0]['name']=='Checkout production' and 'api_key' not in listing['api_keys'][0]
    with client.factory() as session:
        row=session.get(IntegrationCredential,created.json()['id'])
        assert row.key_hash!=key and len(row.key_hash)==64
    headers={'X-API-Key':key}
    decision=client.post('/api/events',json=event('credential-event'),headers=headers)
    assert decision.status_code==200,decision.text
    assert client.get('/api/events',headers=headers).status_code==403
    invalid=client.put('/api/integrations/webhook',json={'url':'http://example.com/hook','enabled':True})
    assert invalid.status_code==422
    configured=client.put('/api/integrations/webhook',json={'url':'https://receiver.example/risk','enabled':True})
    assert configured.status_code==200,configured.text
    secret=configured.json()['signing_secret'];assert secret.startswith('whsec_')
    assert 'signing_secret' not in client.get('/api/integrations').json()['webhook']
    unchanged=client.put('/api/integrations/webhook',json={'url':'https://receiver.example/new','enabled':True})
    assert 'signing_secret' not in unchanged.json()
    rotated=client.put('/api/integrations/webhook',json={'url':'https://receiver.example/new','enabled':True,'rotate_secret':True})
    rotated_secret=rotated.json()['signing_secret'];assert rotated_secret!=secret
    with client.factory() as session:
        endpoint=session.scalar(select(WebhookEndpoint))
        assert rotated_secret not in endpoint.secret_ciphertext
    captured=[]
    class Response:
        def raise_for_status(self):return None
    class Receiver:
        def post(self,url,content,headers):captured.append((url,headers));return Response()
    from app.outbox import dispatch
    monkeypatch.setenv('RISKGUARD_WEBHOOK_URL','https://legacy.example/risk')
    monkeypatch.setenv('RISKGUARD_WEBHOOK_SECRET','legacy-secret')
    assert client.put('/api/integrations/webhook',json={'url':'https://receiver.example/new','enabled':False}).status_code==200
    with client.factory.begin() as session:
        session.info['organisation_id']=DEFAULT_ORGANISATION_ID
        report=dispatch(session,client=Receiver())
    assert report['skipped']=='webhook not configured' and captured==[]
    assert client.put('/api/integrations/webhook',json={'url':'https://receiver.example/new','enabled':True}).status_code==200
    with client.factory.begin() as session:
        session.info['organisation_id']=DEFAULT_ORGANISATION_ID
        report=dispatch(session,client=Receiver())
    assert report['delivered']>=1 and {item[0] for item in captured}=={'https://receiver.example/new'}
    assert all(item[1]['X-RiskGuard-Organisation']==DEFAULT_ORGANISATION_ID for item in captured)
    assert client.delete('/api/integrations/api-keys/'+created.json()['id']).json()['enabled'] is False
    assert client.post('/api/events',json=event('revoked-key'),headers=headers).status_code==401
