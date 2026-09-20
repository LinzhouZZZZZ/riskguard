from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
import pytest
from sqlalchemy import select,func
from test_pipeline import client,event,submit,TEST_PASSWORD,TEST_HASH
from app.models import User,UserSession,Event,Decision,RiskCase,BacktestRun,now
from app.security import issue_session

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
    assert client.post('/api/strategies/'+strategy['id']+'/activate',headers=key).status_code==403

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
