"""Explicit initial administrator creation; never overwrite an existing password."""
import os
from sqlalchemy import select
from .db import Session
from .models import DEFAULT_ORGANISATION_ID, IntegrationCredential, Organisation, User
from .security import hash_api_key, hash_password
from .service import audit

if __name__=='__main__':
    username=os.getenv('RISKGUARD_ADMIN_USERNAME','admin').lower()
    password=os.getenv('RISKGUARD_ADMIN_PASSWORD','')
    with Session.begin() as session:
        if not session.get(Organisation,DEFAULT_ORGANISATION_ID):
            session.add(Organisation(id=DEFAULT_ORGANISATION_ID,slug='default',name='RiskGuard Workspace'))
            session.flush()
        session.info['organisation_id']=DEFAULT_ORGANISATION_ID
        legacy_key=os.getenv('RISKGUARD_API_KEY','')
        legacy_hash=hash_api_key(legacy_key) if legacy_key else ''
        if legacy_key and not session.scalar(select(IntegrationCredential).where(
                IntegrationCredential.organisation_id==DEFAULT_ORGANISATION_ID,
                IntegrationCredential.key_hash==legacy_hash)):
            session.add(IntegrationCredential(organisation_id=DEFAULT_ORGANISATION_ID,name='Legacy environment key '+legacy_hash[:8],
                key_prefix=legacy_key[:12],key_hash=legacy_hash))
        if session.scalar(select(User).where(User.organisation_id==DEFAULT_ORGANISATION_ID,User.role=='ADMIN',User.enabled.is_(True))):
            print('Administrator already configured; credentials unchanged.')
        else:
            if len(password)<12:raise SystemExit('Set RISKGUARD_ADMIN_PASSWORD with at least 12 characters.')
            user=User(username=username,display_name='Administrator',role='ADMIN',password_hash=hash_password(password),
                      organisation_id=DEFAULT_ORGANISATION_ID)
            session.add(user);session.flush()
            audit(session,'bootstrap','CREATE_USER',user.id,{'username':username,'role':'ADMIN'})
            print('Initial administrator created. Password is not printed.')
