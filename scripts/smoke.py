"""Runs in the API container: python ../scripts/smoke.py is not required.
Run locally with RISKGUARD_API_KEY exported, or pipe this script into the container.
"""
import json
import os
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from uuid import uuid4

body = {'event_id':f'smoke-{uuid4()}', 'event_type':'PAYMENT_CREATED',
        'customer_id':'demo-customer', 'timestamp':datetime.now(timezone.utc).isoformat(),
        'device_id':f'smoke-device-{uuid4()}', 'ip_address':'192.0.2.10','country':'AU',
        'payload':{'amount':'4500.00','currency':'AUD'}}
request = Request('http://127.0.0.1:8000/api/events', data=json.dumps(body).encode(),
                  headers={'Content-Type':'application/json','X-API-Key':os.environ['RISKGUARD_API_KEY']})
with urlopen(request) as response:
    result = json.load(response)
assert result['outcome'] in ('REVIEW','BLOCK')
assert result['strategy']['version'] == 1
assert result['features']['transaction_count_10m'] >= 1
print(json.dumps(result, indent=2))
