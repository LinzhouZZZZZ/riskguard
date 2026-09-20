"""Replay deterministic, isolated risk scenarios and emit an acceptance report."""
import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from sqlalchemy.orm import sessionmaker
from .db import make_engine
from .models import Base, Customer, FxRate, ListEntry
from .schemas import EventIn
from .seed import seed
from .service import ingest

def when(base, seconds=0):
    return base + timedelta(seconds=seconds)

def run_case(case):
    engine = make_engine('sqlite://')
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    base = datetime.fromisoformat(case.get('base_time', '2026-01-15T00:00:00+00:00').replace('Z', '+00:00'))
    checks = []
    try:
        with factory.begin() as session:
            seed(session)
            for item in case.get('customers', [{'id':'case-customer','country':'AU','registered_days_before':365}]):
                session.add(Customer(id=item['id'], country=item.get('country'),
                                     registered_at=when(base, -86400*item.get('registered_days_before',365))))
            for item in case.get('fx_rates', []):
                session.add(FxRate(base_currency=item.get('base_currency','AUD'), currency=item['currency'],
                                   rate=item['rate'], effective_at=when(base,item.get('offset_seconds',-3600)),
                                   source=item.get('source','CASE_PACK')))
            for item in case.get('lists', []):
                session.add(ListEntry(entity_type=item['entity_type'],value=item['value'],
                                      reason=item.get('reason','CASE_PACK'),enabled=True))
            session.flush()
            for index, item in enumerate(case['events']):
                body={
                    'event_id':f"{case['id']}-{index+1}", 'event_type':item['event_type'],
                    'customer_id':item.get('customer_id','case-customer'),
                    'timestamp':when(base,item.get('offset_seconds',index)).isoformat(),
                    'device_id':item.get('device_id','case-device'),
                    'ip_address':item.get('ip_address','192.0.2.10'),
                    'country':item.get('country','AU'), 'payload':item.get('payload',{})}
                result=ingest(session,EventIn.model_validate(body),actor='case-pack')
                expected=item.get('expect',{})
                matched=sorted(x['rule'] for x in result['evaluations'] if x['matched'])
                failures=[]
                if 'outcome' in expected and result['outcome']!=expected['outcome']:
                    failures.append(f"outcome {result['outcome']} != {expected['outcome']}")
                if 'score' in expected and result['score']!=expected['score']:
                    failures.append(f"score {result['score']} != {expected['score']}")
                if 'matched_rules' in expected and matched!=sorted(expected['matched_rules']):
                    failures.append(f"matched rules {matched} != {sorted(expected['matched_rules'])}")
                for key,value in expected.get('features',{}).items():
                    if str(result['features'].get(key))!=str(value):
                        failures.append(f"feature {key}={result['features'].get(key)} != {value}")
                checks.append({'event_id':body['event_id'],'passed':not failures,'failures':failures,
                               'outcome':result['outcome'],'score':result['score'],'matched_rules':matched})
    finally:
        engine.dispose()
    return {'id':case['id'],'title':case['title'],'category':case['category'],
            'passed':all(x['passed'] for x in checks),'checks':checks}

def run_pack(path):
    document=json.loads(Path(path).read_text(encoding='utf-8'))
    results=[run_case(case) for case in document['cases']]
    checks=[check for result in results for check in result['checks']]
    return {'pack':document['name'],'version':document['version'],'cases':len(results),
            'checks':len(checks),'passed':sum(x['passed'] for x in results),
            'failed':sum(not x['passed'] for x in results),'results':results}

def main():
    default=Path(__file__).resolve().parents[2]/'evaluation'/'core_cases.json'
    parser=argparse.ArgumentParser(description='Run the RiskGuard core scenario pack')
    parser.add_argument('path',nargs='?',default=default)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args(); report=run_pack(args.path)
    rendered=json.dumps(report,ensure_ascii=False,indent=2)
    if args.output: args.output.write_text(rendered+'\n',encoding='utf-8')
    print(f"{report['pack']} v{report['version']}: {report['passed']}/{report['cases']} cases passed ({report['checks']} checks)")
    for result in report['results']:
        print(('PASS' if result['passed'] else 'FAIL'),result['id'],result['title'])
        for check in result['checks']:
            for failure in check['failures']: print('  ',check['event_id'],failure)
    raise SystemExit(1 if report['failed'] else 0)

if __name__=='__main__': main()
