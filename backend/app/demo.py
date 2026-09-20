"""Explicit local demo dataset. Every synthetic event carries payload.demo=true."""
from datetime import timedelta
from sqlalchemy import select
from .db import Session
from .models import Customer, Event, ListEntry, now
from .schemas import EventIn
from .service import ingest

def run():
    anchor=now().replace(second=0,microsecond=0)-timedelta(hours=2)
    created=0
    with Session.begin() as session:
        for i in range(12):
            id=f'DEMO-C{1024+i}'
            if not session.get(Customer,id):
                session.add(Customer(id=id,country='AU',registered_at=anchor-timedelta(days=90+i*8)))
        if not session.scalar(select(ListEntry).where(ListEntry.entity_type=='device',ListEntry.value=='DEMO-BLOCKED')):
            session.add(ListEntry(entity_type='device',value='DEMO-BLOCKED',reason='本地演示：模拟已确认风险设备'))
    for day in range(7):
        for i in range(15+day):
            external_id=f'DEMO-{day+1:02d}{i+1:03d}'
            with Session.begin() as session:
                if session.scalar(select(Event).where(Event.external_id==external_id)):
                    continue
                customer=f'DEMO-C{1024+(i%12)}'
                device=f'DEMO-DEVICE-{i%12}'
                kind='PAYMENT_CREATED'
                payload={'demo':True,'amount':str(85+i*17),'currency':'AUD'}
                country='AU'
                if i%9==6:
                    payload['amount']='4500.00'; device=f'DEMO-NEW-{day}-{i}'
                elif i%9==7:
                    payload['amount']='6800.00'; device='DEMO-BLOCKED'
                elif i%9==8:
                    kind='LOGIN_ATTEMPT';payload={'demo':True,'success':False};country='SG';device=f'DEMO-LOGIN-{day}-{i}'
                elif i%9==4:
                    kind='USER_REGISTERED';payload={'demo':True}
                elif i%9==5:
                    kind='COUPON_CLAIMED';payload={'demo':True}
                timestamp=anchor-timedelta(days=6-day)+timedelta(minutes=i*3)
                ingest(session,EventIn(event_id=external_id,event_type=kind,customer_id=customer,timestamp=timestamp,
                    device_id=device,ip_address=f'192.0.2.{10+i%12}',country=country,payload=payload))
                created+=1
    print(f'Created {created} labelled demonstration events through the risk pipeline.')

if __name__=='__main__':
    run()
