"""Operator administration, investigation workflow and snapshot backtesting."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import os
import secrets
from typing import Literal
from urllib.parse import urlparse
from fastapi import Depends, HTTPException, Request, Query
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime, field_validator, model_validator
from sqlalchemy import select, func
from .models import (ActionOutbox, User, UserSession, RiskCase, CaseActivity, BacktestRun, Strategy,
    StrategyRule, Rule, Event, Decision, FeatureSnapshot, FraudLabel, FraudLabelRevision, FxRate,
    IntegrationCredential, Organisation, WebhookEndpoint, now)
from .crypto import encrypt_secret
from .security import enforce, hash_password, user_view
from .service import audit, lock_pipeline
from .engine import decide

class Input(BaseModel):
    model_config=ConfigDict(extra='forbid')

class UserCreate(Input):
    username: str=Field(min_length=3,max_length=80,pattern=r'^[a-zA-Z0-9_.-]+$')
    display_name: str=Field(min_length=1,max_length=100)
    role: Literal['ADMIN','MANAGER','ANALYST']
    password: str=Field(min_length=12,max_length=128)
    @field_validator('username')
    @classmethod
    def normalize(cls,value):return value.lower()
    @field_validator('display_name')
    @classmethod
    def name(cls,value):
        if not value.strip():raise ValueError('Display name is required')
        return value.strip()

class UserUpdate(Input):
    role: Literal['ADMIN','MANAGER','ANALYST']
    enabled: bool

class CaseCommand(Input):
    expected_revision: int=Field(ge=1)
    reason: str=Field(min_length=1,max_length=2000)
    @field_validator('reason')
    @classmethod
    def nonblank(cls,value):
        if not value.strip():raise ValueError('A reason is required')
        return value.strip()

class Assignment(CaseCommand):
    assigned_to: str

class BacktestInput(Input):
    strategy_id: str
    start_at: AwareDatetime
    end_at: AwareDatetime
    @model_validator(mode='after')
    def interval(self):
        if self.start_at>=self.end_at:raise ValueError('End time must be after start time')
        return self

class ApprovalNote(Input):
    reason: str=Field(min_length=3,max_length=1000)
    @field_validator('reason')
    @classmethod
    def nonblank(cls,value):
        if not value.strip():raise ValueError('A reason is required')
        return value.strip()

class LabelInput(Input):
    label: Literal['FRAUD','LEGITIMATE']
    source: Literal['CHARGEBACK','CUSTOMER_REPORT','MANUAL','IMPORT']='MANUAL'
    observed_at: AwareDatetime
    loss_amount_base: Decimal | None=Field(default=None,ge=0,max_digits=30,decimal_places=6)
    reason: str=Field(min_length=3,max_length=2000)
    @field_validator('reason')
    @classmethod
    def label_reason(cls,value):
        if not value.strip():raise ValueError('A reason is required')
        return value.strip()
    @model_validator(mode='after')
    def valid_time(self):
        if self.observed_at.astimezone(timezone.utc)>now():raise ValueError('Label observation time cannot be in the future')
        return self

class ApiKeyInput(Input):
    name: str=Field(min_length=3,max_length=100)
    expires_at: AwareDatetime | None=None
    @field_validator('name')
    @classmethod
    def key_name(cls,value):
        if not value.strip():raise ValueError('Credential name is required')
        return value.strip()
    @model_validator(mode='after')
    def future_expiry(self):
        if self.expires_at and self.expires_at.astimezone(timezone.utc)<=now():raise ValueError('Expiry must be in the future')
        return self

class WebhookInput(Input):
    url: str=Field(min_length=8,max_length=2048)
    enabled: bool=True
    rotate_secret: bool=False
    @field_validator('url')
    @classmethod
    def safe_url(cls,value):
        parsed=urlparse(value.strip())
        local=parsed.hostname in ('localhost','127.0.0.1','::1')
        if not parsed.hostname or parsed.username or parsed.password or parsed.fragment or (parsed.scheme!='https' and not (local and parsed.scheme=='http')):
            raise ValueError('Webhook URL must use HTTPS; HTTP is allowed only for localhost')
        return value.strip()

def credential_view(row):
    return {key:getattr(row,key) for key in ('id','name','key_prefix','enabled','expires_at','last_used_at','created_at')}

def get_case(session,id,principal,revision=None):
    case=session.scalar(select(RiskCase).where(RiskCase.id==id).with_for_update())
    if not case or case.organisation_id!=principal.organisation_id:raise HTTPException(404,'case not found')
    if case.status in ('RESOLVED','CLOSED'):raise HTTPException(409,'case already resolved')
    if revision is not None and case.revision!=revision:raise HTTPException(409,'Case changed. Refresh before continuing.')
    return case

def can_work(principal,case):
    enforce(principal,'ADMIN','MANAGER','ANALYST')
    if principal.role=='ANALYST' and case.assigned_to!=principal.id:
        raise HTTPException(403,'Only the assigned investigator can change this case')

def case_log(session,case,principal,action,detail):
    case.revision+=1
    session.add(CaseActivity(case_id=case.id,actor_id=principal.id,action=action,detail=detail))
    audit(session,principal.username,action,case.id,detail)

def save_label(session,event_id,organisation_id,values):
    record=session.scalar(select(FraudLabel).where(
        FraudLabel.organisation_id==organisation_id,FraudLabel.event_id==event_id).with_for_update())
    if record:
        record.current_revision+=1
        for key,value in values.items():setattr(record,key,value)
    else:
        record=FraudLabel(event_id=event_id,organisation_id=organisation_id,current_revision=1,**values)
        session.add(record);session.flush()
    session.add(FraudLabelRevision(label_id=record.id,event_id=event_id,revision=record.current_revision,
        organisation_id=organisation_id,**values))
    return record

def resolve_case(session,id,body,principal):
    case=get_case(session,id,principal,body.expected_revision)
    can_work(principal,case)
    previous=case.status
    case.status,case.resolution,case.reason,case.resolved_at='RESOLVED',body.resolution,body.reason,now()
    decision=session.get(Decision,case.decision_id)
    label='FRAUD' if body.resolution in ('CONFIRMED_FRAUD','BLOCKED') else 'LEGITIMATE'
    save_label(session,decision.event_id,principal.organisation_id,dict(label=label,source='CASE',observed_at=now(),
        actor_id=principal.id,loss_amount_base=None,reason=body.reason))
    case_log(session,case,principal,'RESOLVE_CASE',{'previous_status':previous,'resolution':body.resolution,'reason':body.reason})
    return case

def history(session,id):
    rows=session.execute(select(CaseActivity,User).join(User,User.id==CaseActivity.actor_id).where(CaseActivity.case_id==id).order_by(CaseActivity.created_at,CaseActivity.id)).all()
    return [{'id':a.id,'action':a.action,'detail':a.detail,'created_at':a.created_at,'actor':u.display_name,'username':u.username} for a,u in rows]

def install_operations(app,session_dependency,authenticate):
    dependency=Depends(session_dependency,scope='function')
    auth=[Depends(authenticate)]

    @app.get('/api/me',dependencies=auth)
    def me(request:Request,session=dependency):
        result=user_view(session.get(User,request.state.principal.id))
        organisation=session.get(Organisation,request.state.principal.organisation_id)
        result['organisation']={'id':organisation.id,'slug':organisation.slug,'name':organisation.name}
        return result

    @app.get('/api/integrations',dependencies=auth)
    def integrations(request:Request,session=dependency):
        org=request.state.principal.organisation_id
        keys=list(session.scalars(select(IntegrationCredential).where(
            IntegrationCredential.organisation_id==org).order_by(IntegrationCredential.created_at.desc())))
        endpoint=session.scalar(select(WebhookEndpoint).where(WebhookEndpoint.organisation_id==org))
        return {'api_keys':[credential_view(row) for row in keys],
            'webhook':{'url':endpoint.url,'enabled':endpoint.enabled,'updated_at':endpoint.updated_at,'has_secret':True} if endpoint else None}

    @app.post('/api/integrations/api-keys',dependencies=auth,status_code=201)
    def create_api_key(body:ApiKeyInput,request:Request,session=dependency):
        from .security import hash_api_key
        org=request.state.principal.organisation_id
        if session.scalar(select(IntegrationCredential.id).where(
                IntegrationCredential.organisation_id==org,IntegrationCredential.name==body.name)):
            raise HTTPException(409,'An API credential with this name already exists')
        token='rg_live_'+secrets.token_urlsafe(32)
        row=IntegrationCredential(organisation_id=org,name=body.name,
            key_prefix=token[:16],key_hash=hash_api_key(token),expires_at=body.expires_at,created_by=request.state.principal.id)
        session.add(row);session.flush()
        audit(session,request.state.principal.username,'CREATE_API_CREDENTIAL',row.id,{'name':row.name,'expires_at':body.expires_at.isoformat() if body.expires_at else None})
        return {**credential_view(row),'api_key':token}

    @app.delete('/api/integrations/api-keys/{id}',dependencies=auth)
    def revoke_api_key(id:str,request:Request,session=dependency):
        row=session.get(IntegrationCredential,id)
        if not row or row.organisation_id!=request.state.principal.organisation_id:raise HTTPException(404,'API credential not found')
        row.enabled=False
        audit(session,request.state.principal.username,'REVOKE_API_CREDENTIAL',id,{'name':row.name})
        return credential_view(row)

    @app.put('/api/integrations/webhook',dependencies=auth)
    def configure_webhook(body:WebhookInput,request:Request,session=dependency):
        org=request.state.principal.organisation_id
        row=session.scalar(select(WebhookEndpoint).where(WebhookEndpoint.organisation_id==org).with_for_update())
        generated=None
        def encrypted_new_secret():
            value='whsec_'+secrets.token_urlsafe(32)
            try:return value,encrypt_secret(value)
            except RuntimeError as error:raise HTTPException(503,str(error))
        if not row:
            generated,ciphertext=encrypted_new_secret()
            row=WebhookEndpoint(organisation_id=org,url=body.url,enabled=body.enabled,
                secret_ciphertext=ciphertext,updated_by=request.state.principal.id)
            session.add(row)
        else:
            row.url,row.enabled,row.updated_at,row.updated_by=body.url,body.enabled,now(),request.state.principal.id
            if body.rotate_secret:
                generated,row.secret_ciphertext=encrypted_new_secret()
        session.flush()
        audit(session,request.state.principal.username,'CONFIGURE_WEBHOOK',row.id,
              {'url':body.url,'enabled':body.enabled,'secret_rotated':generated is not None})
        result={'url':row.url,'enabled':row.enabled,'updated_at':row.updated_at,'has_secret':True}
        if generated:result['signing_secret']=generated
        return result

    @app.get('/api/team',dependencies=auth)
    def team(request:Request,session=dependency):
        return [user_view(u) for u in session.scalars(select(User).where(User.organisation_id==request.state.principal.organisation_id,User.enabled.is_(True)).order_by(User.display_name))]

    @app.get('/api/users',dependencies=auth)
    def users(request:Request,session=dependency):
        return [user_view(u) for u in session.scalars(select(User).where(User.organisation_id==request.state.principal.organisation_id).order_by(User.created_at,User.id))]

    @app.post('/api/users',dependencies=auth,status_code=201)
    def create_user(body:UserCreate,request:Request,session=dependency):
        user=User(username=body.username,display_name=body.display_name,role=body.role,password_hash=hash_password(body.password),organisation_id=request.state.principal.organisation_id)
        session.add(user)
        session.flush()
        audit(session,request.state.principal.username,'CREATE_USER',user.id,{'username':user.username,'role':user.role})
        return user_view(user)

    @app.patch('/api/users/{id}',dependencies=auth)
    def update_user(id:str,body:UserUpdate,request:Request,session=dependency):
        lock_pipeline(session)
        user=session.get(User,id)
        if not user or user.organisation_id!=request.state.principal.organisation_id:raise HTTPException(404,'User not found')
        actor=request.state.principal
        if actor.id==id and (not body.enabled or body.role!='ADMIN'):
            raise HTTPException(409,'You cannot disable or demote your own administrator account')
        previous={'role':user.role,'enabled':user.enabled}
        user.role,user.enabled=body.role,body.enabled
        for record in session.scalars(select(UserSession).where(UserSession.user_id==id)):
            record.revoked=True
        audit(session,actor.username,'UPDATE_USER',id,{'previous':previous,'new':body.model_dump()})
        return user_view(user)

    @app.post('/api/users/{id}/revoke-sessions',dependencies=auth)
    def revoke(id:str,request:Request,session=dependency):
        user=session.get(User,id)
        if not user or user.organisation_id!=request.state.principal.organisation_id:raise HTTPException(404,'User not found')
        for record in session.scalars(select(UserSession).where(UserSession.user_id==id)):
            record.revoked=True
        audit(session,request.state.principal.username,'REVOKE_SESSIONS',id,{})
        return {'revoked':True}

    @app.post('/api/cases/{id}/assign',dependencies=auth)
    def assign(id:str,body:Assignment,request:Request,session=dependency):
        actor=request.state.principal
        case=get_case(session,id,actor,body.expected_revision)
        if actor.role=='ANALYST' and (body.assigned_to!=actor.id or case.assigned_to or case.status!='OPEN'):
            raise HTTPException(403,'Investigators may only claim unassigned open cases')
        target=session.get(User,body.assigned_to)
        if not target or target.organisation_id!=actor.organisation_id or not target.enabled:raise HTTPException(422,'Assignee must be an active operator')
        previous=case.assigned_to
        case.assigned_to,case.status=target.id,'ASSIGNED'
        case_log(session,case,actor,'ASSIGN_CASE',{'previous_assignee':previous,'assigned_to':target.id,'assignee':target.display_name,'reason':body.reason})
        return case

    @app.post('/api/cases/{id}/start',dependencies=auth)
    def start(id:str,body:CaseCommand,request:Request,session=dependency):
        actor=request.state.principal
        case=get_case(session,id,actor,body.expected_revision)
        can_work(actor,case)
        if not case.assigned_to or case.status not in ('ASSIGNED','ESCALATED'):
            raise HTTPException(409,'Assign the case before starting an investigation')
        case.status='IN_REVIEW'
        case_log(session,case,actor,'START_INVESTIGATION',{'reason':body.reason})
        return case

    @app.post('/api/cases/{id}/comments',dependencies=auth,status_code=201)
    def comment(id:str,body:CaseCommand,request:Request,session=dependency):
        actor=request.state.principal
        case=get_case(session,id,actor,body.expected_revision)
        can_work(actor,case)
        case_log(session,case,actor,'COMMENT_CASE',{'reason':body.reason})
        return case

    @app.post('/api/cases/{id}/escalate',dependencies=auth)
    def escalate(id:str,body:Assignment,request:Request,session=dependency):
        actor=request.state.principal
        case=get_case(session,id,actor,body.expected_revision)
        can_work(actor,case)
        target=session.get(User,body.assigned_to)
        if not target or target.organisation_id!=actor.organisation_id or not target.enabled or target.role not in ('MANAGER','ADMIN'):
            raise HTTPException(422,'Escalate to an active manager or administrator')
        case.status,case.priority,case.assigned_to='ESCALATED','HIGH',target.id
        case_log(session,case,actor,'ESCALATE_CASE',{'assigned_to':target.id,'assignee':target.display_name,'reason':body.reason})
        return case

    @app.get('/api/backtests',dependencies=auth)
    def backtests(request:Request,limit:int=Query(20,ge=1,le=100),session=dependency):
        rows=session.execute(select(BacktestRun,Strategy,User).join(Strategy,Strategy.id==BacktestRun.strategy_id).join(User,User.id==BacktestRun.actor_id).where(BacktestRun.organisation_id==request.state.principal.organisation_id).order_by(BacktestRun.created_at.desc()).limit(limit)).all()
        return [{'id':r.id,'strategy_id':s.id,'strategy_key':s.key,'version':s.version,'event_type':s.event_type,'created_at':r.created_at,
            'actor':u.display_name,'start_at':r.start_at,'end_at':r.end_at,'total':r.result['total'],'changed':r.result['changed']} for r,s,u in rows]

    @app.get('/api/backtests/{id}',dependencies=auth)
    def backtest_detail(id:str,request:Request,session=dependency):
        run=session.get(BacktestRun,id)
        if not run or run.organisation_id!=request.state.principal.organisation_id:raise HTTPException(404,'Backtest not found')
        return run

    @app.post('/api/strategies/{id}/request-approval',dependencies=auth)
    def request_approval(id:str,body:ApprovalNote,request:Request,session=dependency):
        lock_pipeline(session);strategy=session.get(Strategy,id)
        if not strategy or strategy.organisation_id!=request.state.principal.organisation_id:raise HTTPException(404,'strategy not found')
        if strategy.status!='DRAFT':raise HTTPException(409,'Only a draft strategy can be submitted for approval')
        latest=session.scalar(select(BacktestRun).where(BacktestRun.strategy_id==id).order_by(BacktestRun.created_at.desc()).limit(1))
        minimum=int(os.getenv('RISKGUARD_MIN_BACKTEST_EVENTS','1'))
        if not latest or latest.result.get('total',0)<minimum:
            raise HTTPException(409,f'Run a backtest with at least {minimum} matching events before approval')
        change_rate=latest.result.get('changed',0)/latest.result['total']
        maximum=float(os.getenv('RISKGUARD_MAX_BACKTEST_CHANGE_RATE','0.5'))
        if change_rate>maximum:
            raise HTTPException(409,f'Backtest decision change rate {change_rate:.1%} exceeds release limit {maximum:.1%}')
        strategy.status,strategy.requested_by,strategy.requested_at='APPROVAL_PENDING',request.state.principal.id,now()
        strategy.approval_note=body.reason
        audit(session,request.state.principal.username,'REQUEST_STRATEGY_APPROVAL',id,
              {'reason':body.reason,'backtest_id':latest.id,'events':latest.result['total'],'change_rate':change_rate})
        return strategy

    @app.post('/api/strategies/{id}/approve',dependencies=auth)
    def approve(id:str,body:ApprovalNote,request:Request,session=dependency):
        enforce(request.state.principal,'ADMIN');lock_pipeline(session);strategy=session.get(Strategy,id)
        if not strategy or strategy.organisation_id!=request.state.principal.organisation_id:raise HTTPException(404,'strategy not found')
        if strategy.status!='APPROVAL_PENDING':raise HTTPException(409,'Strategy is not awaiting approval')
        if strategy.requested_by==request.state.principal.id:raise HTTPException(409,'Requester and approver must be different people')
        strategy.status,strategy.approved_by,strategy.approved_at='APPROVED',request.state.principal.id,now()
        strategy.approval_note=(strategy.approval_note or '')+'\nApproval: '+body.reason
        audit(session,request.state.principal.username,'APPROVE_STRATEGY',id,{'reason':body.reason})
        return strategy

    @app.post('/api/strategies/{id}/reject',dependencies=auth)
    def reject(id:str,body:ApprovalNote,request:Request,session=dependency):
        enforce(request.state.principal,'ADMIN');lock_pipeline(session);strategy=session.get(Strategy,id)
        if not strategy or strategy.organisation_id!=request.state.principal.organisation_id:raise HTTPException(404,'strategy not found')
        if strategy.status!='APPROVAL_PENDING':raise HTTPException(409,'Strategy is not awaiting approval')
        strategy.status='DRAFT'
        strategy.approval_note=(strategy.approval_note or '')+'\nRejection: '+body.reason
        strategy.requested_by=strategy.requested_at=None
        audit(session,request.state.principal.username,'REJECT_STRATEGY',id,{'reason':body.reason})
        return strategy

    @app.post('/api/events/{external_id}/label',dependencies=auth)
    def label_event(external_id:str,body:LabelInput,request:Request,session=dependency):
        enforce(request.state.principal,'ADMIN','MANAGER')
        event=session.scalar(select(Event).where(Event.organisation_id==request.state.principal.organisation_id,Event.external_id==external_id))
        if not event:raise HTTPException(404,'event not found')
        values=dict(label=body.label,source=body.source,observed_at=body.observed_at.astimezone(timezone.utc),
                    actor_id=request.state.principal.id,loss_amount_base=body.loss_amount_base,reason=body.reason)
        record=save_label(session,event.id,request.state.principal.organisation_id,values)
        session.flush();audit(session,request.state.principal.username,'LABEL_EVENT',event.id,
                              {'label':body.label,'source':body.source,'observed_at':body.observed_at.isoformat()})
        return record

    @app.get('/api/events/{external_id}/label-history',dependencies=auth)
    def label_history(external_id:str,request:Request,session=dependency):
        event=session.scalar(select(Event).where(Event.organisation_id==request.state.principal.organisation_id,Event.external_id==external_id))
        if not event:raise HTTPException(404,'event not found')
        return list(session.scalars(select(FraudLabelRevision).where(
            FraudLabelRevision.organisation_id==request.state.principal.organisation_id,
            FraudLabelRevision.event_id==event.id).order_by(FraudLabelRevision.revision.desc())))

    @app.get('/api/labels/metrics',dependencies=auth)
    def label_metrics(request:Request,session=dependency):
        rows=session.execute(select(FraudLabel,Decision).join(Decision,Decision.event_id==FraudLabel.event_id).where(FraudLabel.organisation_id==request.state.principal.organisation_id)).all()
        fraud=[d for label,d in rows if label.label=='FRAUD'];legit=[d for label,d in rows if label.label=='LEGITIMATE']
        high=lambda d:d.outcome in ('REVIEW','BLOCK')
        captured=sum(high(d) for d in fraud);false_positive=sum(high(d) for d in legit)
        high_total=captured+false_positive
        loss=sum((label.loss_amount_base or Decimal('0')) for label,_ in rows if label.label=='FRAUD')
        return {'labelled':len(rows),'fraud':len(fraud),'legitimate':len(legit),'captured_fraud':captured,
            'false_positive_high_risk':false_positive,'recall':captured/len(fraud) if fraud else None,
            'precision':captured/high_total if high_total else None,'confirmed_loss_base':str(loss)}

    @app.get('/api/outbox',dependencies=auth)
    def outbox(request:Request,limit:int=Query(100,ge=1,le=500),session=dependency):
        return list(session.scalars(select(ActionOutbox).where(ActionOutbox.organisation_id==request.state.principal.organisation_id).order_by(ActionOutbox.created_at.desc()).limit(limit)))

    @app.post('/api/outbox/dispatch',dependencies=auth)
    def dispatch_outbox(request:Request,session=dependency):
        enforce(request.state.principal,'ADMIN','MANAGER')
        from .outbox import dispatch
        result=dispatch(session);audit(session,request.state.principal.username,'DISPATCH_OUTBOX','batch',result);return result

    @app.post('/api/outbox/{id}/retry',dependencies=auth)
    def retry_outbox(id:str,request:Request,session=dependency):
        enforce(request.state.principal,'ADMIN','MANAGER');row=session.get(ActionOutbox,id)
        if not row or row.organisation_id!=request.state.principal.organisation_id:raise HTTPException(404,'outbox message not found')
        if row.status=='DELIVERED':raise HTTPException(409,'delivered message cannot be retried')
        row.status,row.next_attempt_at='PENDING',now();audit(session,request.state.principal.username,'RETRY_OUTBOX',id,{})
        return row

    @app.get('/api/monitoring',dependencies=auth)
    def monitoring(request:Request,session=dependency):
        org=request.state.principal.organisation_id
        since=now()-timedelta(hours=24)
        outcomes=dict(session.execute(select(Decision.outcome,func.count()).where(
            Decision.organisation_id==org,Decision.created_at>=since).group_by(Decision.outcome)).all())
        delivery=dict(session.execute(select(ActionOutbox.status,func.count()).where(
            ActionOutbox.organisation_id==org).group_by(ActionOutbox.status)).all())
        open_cases=session.scalar(select(func.count()).select_from(RiskCase).where(
            RiskCase.organisation_id==org,RiskCase.status.not_in(['RESOLVED','CLOSED'])))
        aging_cases=session.scalar(select(func.count()).select_from(RiskCase).where(
            RiskCase.organisation_id==org,RiskCase.status.not_in(['RESOLVED','CLOSED']),RiskCase.created_at<since))
        latest_fx=select(FxRate.currency,func.max(FxRate.effective_at).label('latest')).where(
            FxRate.organisation_id==org).group_by(FxRate.currency).subquery()
        stale_fx=session.scalar(select(func.count()).select_from(latest_fx).where(latest_fx.c.latest<since-timedelta(hours=72)))
        alerts=[]
        if delivery.get('DEAD',0):alerts.append({'severity':'CRITICAL','code':'DELIVERY_DEAD','count':delivery['DEAD']})
        if delivery.get('FAILED',0):alerts.append({'severity':'WARNING','code':'DELIVERY_FAILED','count':delivery['FAILED']})
        if aging_cases:alerts.append({'severity':'WARNING','code':'CASE_AGING','count':aging_cases})
        if stale_fx:alerts.append({'severity':'WARNING','code':'FX_STALE','count':stale_fx})
        return {'window_hours':24,'decisions':sum(outcomes.values()),'outcomes':outcomes,'delivery':delivery,
            'open_cases':open_cases,'aging_cases':aging_cases,'stale_fx_pairs':stale_fx,'alerts':alerts,'updated_at':now()}

    @app.post('/api/backtests',dependencies=auth,status_code=201)
    def backtest(body:BacktestInput,request:Request,session=dependency):
        strategy=session.get(Strategy,body.strategy_id)
        if not strategy or strategy.organisation_id!=request.state.principal.organisation_id:raise HTTPException(404,'strategy not found')
        query=select(Event,Decision,FeatureSnapshot).join(Decision,Decision.event_id==Event.id).join(FeatureSnapshot,FeatureSnapshot.event_id==Event.id).where(
            Event.organisation_id==strategy.organisation_id,Event.event_type==strategy.event_type,Event.occurred_at>=body.start_at,Event.occurred_at<body.end_at).order_by(Event.occurred_at,Event.id)
        records=session.execute(query.limit(2001)).all()
        if len(records)>2000:raise HTTPException(422,'Too many events. Choose a smaller time window (maximum 2000).')
        if not records:raise HTTPException(422,'No matching historical events in this time window')
        rules=list(session.scalars(select(Rule).join(StrategyRule,StrategyRule.rule_id==Rule.id).where(StrategyRule.strategy_id==strategy.id)))
        original,candidate,hits,changes=Counter(),Counter(),Counter(),Counter()
        rows=[]
        for event,decision,snapshot in records:
            outcome,score,actions,reason,evaluations=decide(rules,snapshot.values,strategy)
            original[decision.outcome]+=1;candidate[outcome]+=1
            if outcome!=decision.outcome:changes[f'{decision.outcome} → {outcome}']+=1
            matched=[r.key for r,m,_ in evaluations if m]
            hits.update(matched)
            rows.append({'event_id':event.external_id,'original_outcome':decision.outcome,'candidate_outcome':outcome,
                'original_score':decision.score,'candidate_score':score,'matched_rules':matched,'original_strategy_id':decision.strategy_id,
                'feature_versions':snapshot.definition_versions})
        run=BacktestRun(strategy_id=strategy.id,actor_id=request.state.principal.id,start_at=body.start_at,end_at=body.end_at,organisation_id=strategy.organisation_id,
            result={'method':'SAVED_FEATURE_SNAPSHOTS','total':len(rows),'changed':sum(changes.values()),'original':dict(original),
                    'candidate':dict(candidate),'transitions':dict(changes),'rule_hits':dict(hits),'events':rows})
        session.add(run);session.flush()
        audit(session,request.state.principal.username,'RUN_BACKTEST',run.id,{'strategy_id':strategy.id,'total':len(rows)})
        return run
