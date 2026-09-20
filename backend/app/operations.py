"""Operator administration, investigation workflow and snapshot backtesting."""
from collections import Counter
from datetime import datetime
from typing import Literal
from fastapi import Depends, HTTPException, Request, Query
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime, field_validator, model_validator
from sqlalchemy import select, func
from .models import User, UserSession, RiskCase, CaseActivity, BacktestRun, Strategy, StrategyRule, Rule, Event, Decision, FeatureSnapshot, now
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

def get_case(session,id,principal,revision=None):
    case=session.scalar(select(RiskCase).where(RiskCase.id==id).with_for_update())
    if not case:raise HTTPException(404,'case not found')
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

def resolve_case(session,id,body,principal):
    case=get_case(session,id,principal,body.expected_revision)
    can_work(principal,case)
    previous=case.status
    case.status,case.resolution,case.reason,case.resolved_at='RESOLVED',body.resolution,body.reason,now()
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
        return user_view(session.get(User,request.state.principal.id))

    @app.get('/api/team',dependencies=auth)
    def team(session=dependency):
        return [user_view(u) for u in session.scalars(select(User).where(User.enabled.is_(True)).order_by(User.display_name))]

    @app.get('/api/users',dependencies=auth)
    def users(session=dependency):
        return [user_view(u) for u in session.scalars(select(User).order_by(User.created_at,User.id))]

    @app.post('/api/users',dependencies=auth,status_code=201)
    def create_user(body:UserCreate,request:Request,session=dependency):
        user=User(username=body.username,display_name=body.display_name,role=body.role,password_hash=hash_password(body.password))
        session.add(user)
        session.flush()
        audit(session,request.state.principal.username,'CREATE_USER',user.id,{'username':user.username,'role':user.role})
        return user_view(user)

    @app.patch('/api/users/{id}',dependencies=auth)
    def update_user(id:str,body:UserUpdate,request:Request,session=dependency):
        lock_pipeline(session)
        user=session.get(User,id)
        if not user:raise HTTPException(404,'User not found')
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
        if not session.get(User,id):raise HTTPException(404,'User not found')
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
        if not target or not target.enabled:raise HTTPException(422,'Assignee must be an active operator')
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
        if not target or not target.enabled or target.role not in ('MANAGER','ADMIN'):
            raise HTTPException(422,'Escalate to an active manager or administrator')
        case.status,case.priority,case.assigned_to='ESCALATED','HIGH',target.id
        case_log(session,case,actor,'ESCALATE_CASE',{'assigned_to':target.id,'assignee':target.display_name,'reason':body.reason})
        return case

    @app.get('/api/backtests',dependencies=auth)
    def backtests(limit:int=Query(20,ge=1,le=100),session=dependency):
        rows=session.execute(select(BacktestRun,Strategy,User).join(Strategy,Strategy.id==BacktestRun.strategy_id).join(User,User.id==BacktestRun.actor_id).order_by(BacktestRun.created_at.desc()).limit(limit)).all()
        return [{'id':r.id,'strategy_id':s.id,'strategy_key':s.key,'version':s.version,'event_type':s.event_type,'created_at':r.created_at,
            'actor':u.display_name,'start_at':r.start_at,'end_at':r.end_at,'total':r.result['total'],'changed':r.result['changed']} for r,s,u in rows]

    @app.get('/api/backtests/{id}',dependencies=auth)
    def backtest_detail(id:str,session=dependency):
        run=session.get(BacktestRun,id)
        if not run:raise HTTPException(404,'Backtest not found')
        return run

    @app.post('/api/backtests',dependencies=auth,status_code=201)
    def backtest(body:BacktestInput,request:Request,session=dependency):
        strategy=session.get(Strategy,body.strategy_id)
        if not strategy:raise HTTPException(404,'strategy not found')
        query=select(Event,Decision,FeatureSnapshot).join(Decision,Decision.event_id==Event.id).join(FeatureSnapshot,FeatureSnapshot.event_id==Event.id).where(
            Event.event_type==strategy.event_type,Event.occurred_at>=body.start_at,Event.occurred_at<body.end_at).order_by(Event.occurred_at,Event.id)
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
        run=BacktestRun(strategy_id=strategy.id,actor_id=request.state.principal.id,start_at=body.start_at,end_at=body.end_at,
            result={'method':'SAVED_FEATURE_SNAPSHOTS','total':len(rows),'changed':sum(changes.values()),'original':dict(original),
                    'candidate':dict(candidate),'transitions':dict(changes),'rule_hits':dict(hits),'events':rows})
        session.add(run);session.flush()
        audit(session,request.state.principal.username,'RUN_BACKTEST',run.id,{'strategy_id':strategy.id,'total':len(rows)})
        return run
