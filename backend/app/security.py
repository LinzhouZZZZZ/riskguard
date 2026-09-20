"""Named staff sessions and role enforcement; API keys are ingestion-only."""
import hashlib
import os
import secrets
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import timedelta
from threading import Lock
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from fastapi import HTTPException
from sqlalchemy import select, text
from .features import utc
from .models import DEFAULT_ORGANISATION_ID, IntegrationCredential, Organisation, User, UserSession, now

hasher=PasswordHasher(time_cost=3,memory_cost=65536,parallelism=2)
dummy_hash=hasher.hash(secrets.token_urlsafe(32))
attempts=defaultdict(deque)
attempt_lock=Lock()

def hash_password(password):
    return hasher.hash(password)

def verify_password(password,encoded):
    try:return hasher.verify(encoded,password)
    except (VerificationError,InvalidHashError):return False

def issue_session(session,user):
    token=secrets.token_urlsafe(48)
    session.add(UserSession(token_hash=hashlib.sha256(token.encode()).hexdigest(),user_id=user.id,expires_at=now()+timedelta(hours=8)))
    return token

def hash_api_key(value):return hashlib.sha256(value.encode()).hexdigest()

@dataclass
class Principal:
    id: str
    username: str
    display_name: str
    role: str
    organisation_id: str

def user_view(user):
    return {key:getattr(user,key) for key in ('id','username','display_name','role','enabled','organisation_id')}

def enforce(principal,*roles):
    if principal.role not in roles:raise HTTPException(403,'Permission denied')

def authenticate_request(request,session):
    key=request.headers.get('x-api-key','')
    if key:
        credential=session.scalar(select(IntegrationCredential).where(IntegrationCredential.key_hash==hash_api_key(key)))
        if credential:
            if not credential.enabled or (credential.expires_at and utc(credential.expires_at)<=now()):
                raise HTTPException(401,'invalid API credential')
            organisation=session.get(Organisation,credential.organisation_id)
            if not organisation or not organisation.enabled:raise HTTPException(403,'organisation is disabled')
            if not credential.last_used_at or utc(credential.last_used_at)<now()-timedelta(minutes=5):credential.last_used_at=now()
            principal=Principal(credential.id,'api:'+credential.name,credential.name,'SERVICE',credential.organisation_id)
        else:
            expected=os.getenv('RISKGUARD_API_KEY','')
            if not expected or not secrets.compare_digest(key,expected):raise HTTPException(401,'invalid API credential')
            principal=Principal('integration','integration','Integration','SERVICE',os.getenv('RISKGUARD_DEFAULT_ORGANISATION_ID',DEFAULT_ORGANISATION_ID))
    else:
        authorization=request.headers.get('authorization','')
        token=authorization[7:] if authorization.startswith('Bearer ') else request.cookies.get('riskguard_session','')
        record=session.get(UserSession,hashlib.sha256(token.encode()).hexdigest()) if token else None
        user=session.get(User,record.user_id) if record else None
        if not record or record.revoked or utc(record.expires_at)<=now() or not user or not user.enabled:
            raise HTTPException(401,'invalid API credential')
        organisation=session.get(Organisation,user.organisation_id)
        if not organisation or not organisation.enabled:raise HTTPException(403,'organisation is disabled')
        principal=Principal(user.id,user.username,user.display_name,user.role,user.organisation_id)
    session.info['organisation_id']=principal.organisation_id
    if session.bind.dialect.name=='postgresql':
        session.execute(text("SELECT set_config('app.current_organisation', :organisation_id, true)"),{'organisation_id':principal.organisation_id})
    path=request.url.path
    if principal.role=='SERVICE':
        if not (request.method=='POST' and path in ['/api/events','/api/customers']):
            raise HTTPException(403,'Integration keys can only submit customers and events')
    elif path.startswith(('/api/users','/api/integrations')):
        enforce(principal,'ADMIN')
    elif request.method not in ('GET','HEAD'):
        if '/activate' in path or '/approve' in path or '/reject' in path:enforce(principal,'ADMIN')
        elif path.startswith(('/api/rules','/api/strategies','/api/lists','/api/fx-rates','/api/console/strategies','/api/backtests','/api/outbox','/api/events/')):
            enforce(principal,'ADMIN','MANAGER')
    request.state.principal=principal
    return principal

def throttle_login(ip):
    # Single-process local deployment. Use a shared limiter for multiple workers.
    current=time.monotonic()
    with attempt_lock:
        if len(attempts)>10000:
            for key in list(attempts):
                if not attempts[key] or current-attempts[key][-1]>60:del attempts[key]
        queue=attempts[ip]
        while queue and current-queue[0]>60:queue.popleft()
        if len(queue)>=10:raise HTTPException(429,'Too many login attempts. Try again in one minute.')
        queue.append(current)
