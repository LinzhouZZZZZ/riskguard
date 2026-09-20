from test_pipeline import client, event, submit


def test_overview_filters_and_evidence(client):
    submit(client,event('console-review',payload={'amount':'4500.00','currency':'AUD'}))
    summary=client.get('/api/console/overview').json()
    assert summary['total']==1 and summary['pending_cases']==1
    assert sum(d['total'] for d in summary['trend'])==1
    assert client.get('/api/console/events?outcome=REVIEW&q=console').json()['total']==1
    assert client.get('/api/console/events?outcome=BLOCK').json()['total']==0
    assert client.get('/api/console/cases?status=PENDING').json()['total']==1
    assert len(client.get('/api/console/strategies').json())==6
    assert client.get('/api/console/audit').json()['total']>=1

def test_cookie_session_and_csrf(client):
    client.headers.pop('Authorization')
    assert client.get('/api/console/overview').status_code==401
    assert client.post('/api/console/session',json={'username':'admin','password':'wrong'}).status_code==401
    result=client.post('/api/console/session',json={'username':'admin','password':'Test-password-123!'})
    assert result.status_code==200
    assert 'HttpOnly' in result.headers['set-cookie'] and 'SameSite=strict' in result.headers['set-cookie']
    assert client.get('/api/console/overview').status_code==200
    assert client.post('/api/events',json=event(),headers={'Origin':'https://untrusted.example'}).status_code==403
    assert client.post('/api/events',json=event(),headers={'Origin':'http://testserver'}).status_code==200
    assert client.delete('/api/console/session',headers={'Origin':'http://testserver'}).status_code==200
    assert client.get('/api/console/overview').status_code==401


def test_atomic_strategy_revision(client):
    from copy import deepcopy
    source=next(s for s in client.get('/api/console/strategies').json() if s['event_type']=='PAYMENT_CREATED')
    body={'review_threshold':45,'block_threshold':75,'rules':[
        {k:r[k] for k in ['id','condition','weight','outcome']} for r in source['rules']]}
    index=next(i for i,r in enumerate(source['rules']) if r['key']=='R001')
    body['rules'][index]['condition']['value']=3500
    result=client.post(f"/api/console/strategies/{source['id']}/revise",json=body)
    assert result.status_code==201 and result.json()['version']==2
    result=client.post(f"/api/console/strategies/{source['id']}/revise",json=body)
    assert result.status_code==201 and result.json()['version']==3
    versions=client.get('/api/console/strategies').json()
    assert next(s for s in versions if s['status']=='ACTIVE' and s['key']==source['key'])['version']==1
    before=client.get('/api/rules?limit=100').json()
    broken=deepcopy(body)
    broken['rules'][-1]['condition']={'feature':'unknown','op':'==','value':True}
    assert client.post(f"/api/console/strategies/{source['id']}/revise",json=broken).status_code==422
    assert client.get('/api/rules?limit=100').json()==before
