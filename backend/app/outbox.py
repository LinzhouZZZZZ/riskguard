"""Signed, retryable decision webhook dispatcher."""
import argparse
import hashlib
import hmac
import json
import os
import time
from datetime import timedelta
import httpx
from sqlalchemy import select
from .db import Session
from .models import ActionOutbox, now

def dispatch(session, limit=50, client=None):
    url=os.getenv('RISKGUARD_WEBHOOK_URL','').strip()
    secret=os.getenv('RISKGUARD_WEBHOOK_SECRET','')
    if not url or not secret:return {'delivered':0,'failed':0,'skipped':'webhook not configured'}
    conditions=[ActionOutbox.status.in_(['PENDING','FAILED']),ActionOutbox.next_attempt_at<=now()]
    if session.info.get('organisation_id'):
        conditions.append(ActionOutbox.organisation_id==session.info['organisation_id'])
    rows=list(session.scalars(select(ActionOutbox).where(*conditions)
        .order_by(ActionOutbox.created_at,ActionOutbox.id).limit(limit).with_for_update(skip_locked=True)))
    delivered=failed=0; owned=client is None
    client=client or httpx.Client(timeout=10,follow_redirects=False)
    try:
        for row in rows:
            body=json.dumps(row.payload,sort_keys=True,separators=(',',':')).encode()
            signature=hmac.new(secret.encode(),body,hashlib.sha256).hexdigest()
            try:
                response=client.post(url,content=body,headers={'Content-Type':'application/json',
                    'X-RiskGuard-Event':row.event_key,'X-RiskGuard-Signature':'sha256='+signature})
                response.raise_for_status()
                row.status,row.delivered_at,row.last_error='DELIVERED',now(),None;delivered+=1
            except Exception as error:
                maximum=max(1,int(os.getenv('RISKGUARD_WEBHOOK_MAX_ATTEMPTS','8')))
                row.status='DEAD' if row.attempts+1>=maximum else 'FAILED'
                row.last_error=str(error)[:1000];failed+=1
            row.attempts+=1
            row.next_attempt_at=now()+timedelta(seconds=min(3600,30*(2**min(row.attempts-1,7))))
    finally:
        if owned:client.close()
    return {'delivered':delivered,'failed':failed,'selected':len(rows)}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--limit',type=int,default=50);parser.add_argument('--watch',action='store_true');parser.add_argument('--interval',type=float,default=5);args=parser.parse_args()
    while True:
        with Session.begin() as session:result=dispatch(session,max(1,min(args.limit,500)))
        if not args.watch or result.get('delivered') or result.get('failed'):print(json.dumps(result),flush=True)
        if not args.watch:break
        time.sleep(max(1,args.interval))
if __name__=='__main__':main()
