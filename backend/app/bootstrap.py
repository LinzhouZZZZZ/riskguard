"""Explicit initial administrator creation; never overwrite an existing password."""
import os
from sqlalchemy import select
from .db import Session
from .models import User
from .security import hash_password
from .service import audit

if __name__=='__main__':
    username=os.getenv('RISKGUARD_ADMIN_USERNAME','admin').lower()
    password=os.getenv('RISKGUARD_ADMIN_PASSWORD','')
    with Session.begin() as session:
        if session.scalar(select(User).where(User.role=='ADMIN',User.enabled.is_(True))):
            print('Administrator already configured; credentials unchanged.')
        else:
            if len(password)<12:raise SystemExit('Set RISKGUARD_ADMIN_PASSWORD with at least 12 characters.')
            user=User(username=username,display_name='Administrator',role='ADMIN',password_hash=hash_password(password))
            session.add(user);session.flush()
            audit(session,'bootstrap','CREATE_USER',user.id,{'username':username,'role':'ADMIN'})
            print('Initial administrator created. Password is not printed.')
