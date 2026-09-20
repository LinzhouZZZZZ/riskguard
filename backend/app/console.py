"""Same-origin operations console: aggregate read models and signed sessions."""
import hashlib
import hmac
import os
import secrets
import time
from datetime import timedelta
from pathlib import Path
from fastapi import Depends, HTTPException, Request, Response, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import select, func, or_
from .models import Event, Decision, RiskCase, Rule, Strategy, StrategyRule, AuditLog, now

class Login(BaseModel):
    username: str = Field(min_length=1,max_length=80)
    password: str = Field(min_length=1,max_length=128)

class RuleEdit(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: str
    condition: dict
    weight: int = Field(ge=0,le=100)
    outcome: str | None

class Revision(BaseModel):
    model_config = ConfigDict(extra='forbid')
    review_threshold: int = Field(ge=1,le=99)
    block_threshold: int = Field(ge=2,le=100)
    rules: list[RuleEdit] = Field(min_length=1,max_length=100)

def install_console(app, session_dependency, authenticate):
    session_dep = Depends(session_dependency, scope='function')
    auth = [Depends(authenticate)]

    @app.middleware('http')
    async def same_origin(request, call_next):
        # Cookie-authenticated mutations require the exact same origin (CSRF protection).
        if request.method not in ('GET','HEAD','OPTIONS') and request.cookies.get('riskguard_session') and not request.headers.get('x-api-key'):
            if request.headers.get('origin') != str(request.base_url).rstrip('/'):
                return Response('Cross-origin request rejected', status_code=403)
        response = await call_next(request)
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        if request.url.path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    @app.post('/api/console/session')
    def login(body: Login, response: Response, request: Request, session=session_dep):
        from .security import throttle_login, verify_password, dummy_hash, issue_session, user_view
        from .models import User
        from .service import audit
        throttle_login(request.client.host if request.client else 'unknown')
        user=session.scalar(select(User).where(User.username==body.username.lower()))
        valid=verify_password(body.password,user.password_hash if user else dummy_hash)
        if not valid or not user or not user.enabled:
            raise HTTPException(401,'Invalid username or password')
        session.info['organisation_id']=user.organisation_id
        token=issue_session(session,user)
        response.set_cookie('riskguard_session', token, httponly=True, samesite='strict', secure=request.url.scheme=='https', max_age=28800)
        audit(session,user.username,'LOGIN',user.id,{})
        return user_view(user)

    @app.delete('/api/console/session')
    def logout(response: Response, request: Request, session=session_dep):
        from .models import UserSession
        token=request.cookies.get('riskguard_session','')
        record=session.get(UserSession,hashlib.sha256(token.encode()).hexdigest()) if token else None
        if record:record.revoked=True
        response.delete_cookie('riskguard_session')
        return {'authenticated': False}

    @app.get('/api/console/overview', dependencies=auth)
    def overview(request:Request,session=session_dep):
        org=request.state.principal.organisation_id
        counts = dict(session.execute(select(Decision.outcome, func.count()).where(Decision.organisation_id==org).group_by(Decision.outcome)).all())
        total = sum(counts.values())
        pending = session.scalar(select(func.count()).select_from(RiskCase).where(RiskCase.organisation_id==org,RiskCase.status.not_in(['RESOLVED','CLOSED'])))
        start = now().replace(hour=0,minute=0,second=0,microsecond=0)-timedelta(days=6)
        grouped = session.execute(select(func.date(Event.occurred_at), Decision.outcome, func.count()).join(Decision, Decision.event_id==Event.id).where(Event.organisation_id==org,Event.occurred_at>=start).group_by(func.date(Event.occurred_at),Decision.outcome)).all()
        buckets = {str((start+timedelta(days=i)).date()): {'date':str((start+timedelta(days=i)).date()),'total':0,'risk':0} for i in range(7)}
        for day, outcome, count in grouped:
            if str(day) in buckets:
                buckets[str(day)]['total'] += count
                buckets[str(day)]['risk'] += count if outcome != 'ALLOW' else 0
        return {'total':total, 'counts':counts, 'pending_cases':pending,
                'active_strategies':session.scalar(select(func.count()).select_from(Strategy).where(Strategy.organisation_id==org,Strategy.status=='ACTIVE')),
                'trend':list(buckets.values()), 'updated_at':now()}

    @app.get('/api/console/events', dependencies=auth)
    def events(request:Request,q: str='', outcome: str='', event_type: str='', limit: int=Query(10,ge=1,le=100), offset: int=Query(0,ge=0), session=session_dep):
        query = select(Event,Decision).join(Decision,Decision.event_id==Event.id).where(Event.organisation_id==request.state.principal.organisation_id)
        if q:
            query = query.where(or_(Event.external_id.contains(q,autoescape=True),Event.customer_id.contains(q,autoescape=True)))
        if outcome: query = query.where(Decision.outcome==outcome)
        if event_type: query = query.where(Event.event_type==event_type)
        total = session.scalar(select(func.count()).select_from(query.subquery()))
        rows = session.execute(query.order_by(Event.occurred_at.desc(),Event.id).limit(limit).offset(offset)).all()
        return {'total':total,'items':[{'id':e.id,'event_id':e.external_id,'event_type':e.event_type,'customer_id':e.customer_id,
            'timestamp':e.occurred_at,'country':e.country,'amount':e.payload.get('amount'),'currency':e.payload.get('currency'),
            'outcome':d.outcome,'score':d.score,'demo':e.payload.get('demo',False)} for e,d in rows]}

    @app.get('/api/console/cases', dependencies=auth)
    def cases(request:Request, status: str='', mine:bool=False, limit: int=Query(20,ge=1,le=100), offset: int=Query(0,ge=0), session=session_dep):
        query = select(RiskCase,Decision,Event).join(Decision,Decision.id==RiskCase.decision_id).join(Event,Event.id==Decision.event_id).where(RiskCase.organisation_id==request.state.principal.organisation_id)
        if status == 'PENDING': query = query.where(RiskCase.status.not_in(['RESOLVED','CLOSED']))
        elif status: query=query.where(RiskCase.status==status)
        if mine: query=query.where(RiskCase.assigned_to==request.state.principal.id)
        total=session.scalar(select(func.count()).select_from(query.subquery()))
        rows=session.execute(query.order_by(RiskCase.created_at.desc(),RiskCase.id).limit(limit).offset(offset)).all()
        return {'total':total,'items':[{'id':c.id,'status':c.status,'resolution':c.resolution,'reason':c.reason,'created_at':c.created_at,'assigned_to':c.assigned_to,'priority':c.priority,'revision':c.revision,
            'event_id':e.external_id,'customer_id':e.customer_id,'event_type':e.event_type,'score':d.score,'amount':e.payload.get('amount'),
            'currency':e.payload.get('currency'),'demo':e.payload.get('demo',False)} for c,d,e in rows]}

    @app.get('/api/console/strategies', dependencies=auth)
    def strategies(request:Request,session=session_dep):
        strategies=list(session.scalars(select(Strategy).where(Strategy.organisation_id==request.state.principal.organisation_id).order_by(Strategy.event_type,Strategy.version.desc())))
        result=[]
        for s in strategies:
            rules=list(session.scalars(select(Rule).join(StrategyRule,StrategyRule.rule_id==Rule.id).where(StrategyRule.strategy_id==s.id).order_by(Rule.priority,Rule.key)))
            result.append({'id':s.id,'key':s.key,'version':s.version,'event_type':s.event_type,'status':s.status,
                'review_threshold':s.review_threshold,'block_threshold':s.block_threshold,
                'requested_by':s.requested_by,'requested_at':s.requested_at,'approved_by':s.approved_by,
                'approved_at':s.approved_at,'approval_note':s.approval_note,
                'rules':[{'id':r.id,'key':r.key,'version':r.version,'kind':r.kind,'condition':r.condition,'weight':r.weight,'outcome':r.outcome} for r in rules]})
        return result

    @app.get('/api/console/audit', dependencies=auth)
    def audit(request:Request,limit: int=Query(30,ge=1,le=100), offset: int=Query(0,ge=0), session=session_dep):
        org=request.state.principal.organisation_id
        return {'total':session.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.organisation_id==org)),
                'items':list(session.scalars(select(AuditLog).where(AuditLog.organisation_id==org).order_by(AuditLog.created_at.desc(),AuditLog.id).limit(limit).offset(offset)))}

    @app.post('/api/console/strategies/{id}/revise', dependencies=auth, status_code=201)
    def revise(id: str, body: Revision, request: Request, session=session_dep):
        from .service import lock_pipeline, audit
        from .schemas import RuleIn
        from .engine import validate_condition
        lock_pipeline(session)
        source=session.get(Strategy,id)
        if not source or source.organisation_id!=request.state.principal.organisation_id:
            raise HTTPException(404,'策略不存在')
        if body.review_threshold>=body.block_threshold:
            raise HTTPException(422,'拦截阈值必须大于复核阈值')
        originals={r.id:r for r in session.scalars(select(Rule).join(StrategyRule,StrategyRule.rule_id==Rule.id).where(StrategyRule.strategy_id==id))}
        if set(originals)!={r.id for r in body.rules} or len(body.rules)!=len(originals):
            raise HTTPException(422,'规则集合必须与原策略一致')
        selected=[]
        for edit in body.rules:
            old=originals[edit.id]
            if edit.condition==old.condition and edit.weight==old.weight and edit.outcome==old.outcome:
                selected.append(old.id)
                continue
            version=session.scalar(select(func.max(Rule.version)).where(Rule.organisation_id==source.organisation_id,Rule.key==old.key))+1
            try:
                validated=RuleIn(key=old.key,version=version,event_type=old.event_type,kind=old.kind,
                    condition=edit.condition,weight=edit.weight,outcome=edit.outcome,priority=old.priority)
                validate_condition(validated.condition)
            except (ValueError,TypeError) as error:
                raise HTTPException(422,str(error))
            rule=Rule(**validated.model_dump(),organisation_id=source.organisation_id)
            session.add(rule)
            session.flush()
            selected.append(rule.id)
            audit(session,request.state.principal.username,'CREATE_RULE_VERSION',rule.id,validated.model_dump())
        version=session.scalar(select(func.max(Strategy.version)).where(Strategy.organisation_id==source.organisation_id,Strategy.key==source.key))+1
        strategy=Strategy(key=source.key,version=version,event_type=source.event_type,
            review_threshold=body.review_threshold,block_threshold=body.block_threshold,status='DRAFT',organisation_id=source.organisation_id)
        session.add(strategy)
        session.flush()
        session.add_all(StrategyRule(strategy_id=strategy.id,rule_id=rid) for rid in selected)
        audit(session,request.state.principal.username,'CREATE_STRATEGY_VERSION',strategy.id,{'source':id,'version':version,'rule_ids':selected})
        return {'id':strategy.id,'version':version,'status':strategy.status}

    static = Path(__file__).resolve().parents[1] / 'static'
    if static.is_dir():
        app.mount('/assets', StaticFiles(directory=static/'assets'), name='console-assets')
        @app.get('/', include_in_schema=False)
        def console():
            return FileResponse(static/'index.html', headers={'Cache-Control':'no-cache'})
