import os
import secrets
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from .db import Session
from .engine import validate_condition
from .features import BASE_CURRENCY, CATALOG
from .models import (AuditLog, Customer, Decision, Event, FeatureDefinition, FraudLabel, FxRate, ListEntry,
                     RiskCase, Rule, Strategy, StrategyRule, now)
from .schemas import CustomerIn, EventIn, FxRateIn, ListIn, ResolutionIn, RuleIn, StrategyIn
from .service import audit, decision_view, ingest, lock_pipeline
from fastapi import Request

app = FastAPI(title='RiskGuard SME Risk Control Platform', version='0.2.2')

def session_dependency():
    with Session() as session:
        try:
            with session.begin():
                yield session
        except IntegrityError:
            raise HTTPException(409, 'duplicate record or database constraint violation')

SessionDep = Depends(session_dependency, scope='function')

def authenticate(request: Request, session=SessionDep):
    from .security import authenticate_request
    return authenticate_request(request,session)

AUTH = [Depends(authenticate)]

@app.get('/health/live')
def live():
    return {'status': 'ok'}

@app.get('/health/ready')
def ready(session=SessionDep):
    session.execute(text('SELECT 1'))
    session.execute(select(FeatureDefinition).limit(1))
    return {'status': 'ready'}

@app.post('/api/customers', dependencies=AUTH, status_code=201)
def customer_create(body: CustomerIn, request: Request, session=SessionDep):
    customer = Customer(**body.model_dump(),organisation_id=request.state.principal.organisation_id)
    session.add(customer)
    session.flush()
    audit(session, request.state.principal.username, 'CREATE_CUSTOMER', customer.id, {})
    return customer

@app.post('/api/events', dependencies=AUTH)
def event_create(body: EventIn, request: Request, session=SessionDep):
    return ingest(session, body, request.state.principal.username,request.state.principal.organisation_id)

@app.get('/api/events', dependencies=AUTH)
def events(request:Request,limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), session=SessionDep):
    return list(session.scalars(select(Event).where(Event.organisation_id==request.state.principal.organisation_id).order_by(Event.created_at.desc(), Event.id).offset(offset).limit(limit)))

@app.get('/api/events/{external_id}', dependencies=AUTH)
def event_detail(external_id: str,request:Request, session=SessionDep):
    event = session.scalar(select(Event).where(Event.organisation_id==request.state.principal.organisation_id,Event.external_id == external_id))
    if not event:
        raise HTTPException(404, 'event not found')
    return {'event': event, 'decision': decision_view(session, session.scalar(select(Decision).where(Decision.event_id == event.id))),
            'label':session.scalar(select(FraudLabel).where(FraudLabel.event_id==event.id))}

@app.get('/api/features', dependencies=AUTH)
def features(session=SessionDep):
    return list(session.scalars(select(FeatureDefinition)))

@app.get('/api/fx-rates', dependencies=AUTH)
def fx_rates(request:Request,limit: int = Query(100, ge=1, le=500), session=SessionDep):
    return list(session.scalars(select(FxRate).order_by(
        FxRate.base_currency, FxRate.currency, FxRate.effective_at.desc()).where(FxRate.organisation_id==request.state.principal.organisation_id).limit(limit)))

@app.post('/api/fx-rates', dependencies=AUTH, status_code=201)
def fx_rate_create(body: FxRateIn, request: Request, session=SessionDep):
    if body.base_currency != BASE_CURRENCY:
        raise HTTPException(422, f'base_currency must be {BASE_CURRENCY}')
    rate = FxRate(**body.model_dump(),organisation_id=request.state.principal.organisation_id)
    session.add(rate)
    session.flush()
    audit(session, request.state.principal.username, 'CREATE_FX_RATE', rate.id,
          {**body.model_dump(mode='json'), 'rate': str(body.rate)})
    return rate

@app.post('/api/rules', dependencies=AUTH, status_code=201)
def rule_create(body: RuleIn, request: Request, session=SessionDep):
    try:
        validate_condition(body.condition)
    except (ValueError, TypeError) as error:
        raise HTTPException(422, str(error))
    rule = Rule(**body.model_dump(),organisation_id=request.state.principal.organisation_id)
    session.add(rule)
    session.flush()
    audit(session, request.state.principal.username, 'CREATE_RULE_VERSION', rule.id, body.model_dump())
    return rule

@app.get('/api/rules', dependencies=AUTH)
def rules(request:Request,limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), session=SessionDep):
    return list(session.scalars(select(Rule).where(Rule.organisation_id==request.state.principal.organisation_id).order_by(Rule.key, Rule.version).offset(offset).limit(limit)))

@app.post('/api/strategies', dependencies=AUTH, status_code=201)
def strategy_create(body: StrategyIn, request: Request, session=SessionDep):
    rules = list(session.scalars(select(Rule).where(Rule.organisation_id==request.state.principal.organisation_id,Rule.id.in_(body.rule_ids))))
    if len(rules) != len(body.rule_ids) or any(r.event_type != body.event_type for r in rules):
        raise HTTPException(422, 'all rules must exist and match strategy event type')
    strategy = Strategy(**body.model_dump(exclude={'rule_ids'}),organisation_id=request.state.principal.organisation_id)
    session.add(strategy)
    session.flush()
    session.add_all([StrategyRule(strategy_id=strategy.id, rule_id=id) for id in body.rule_ids])
    audit(session, request.state.principal.username, 'CREATE_STRATEGY_VERSION', strategy.id, body.model_dump())
    return strategy

@app.get('/api/strategies', dependencies=AUTH)
def strategies(request:Request,limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), session=SessionDep):
    return list(session.scalars(select(Strategy).where(Strategy.organisation_id==request.state.principal.organisation_id).order_by(Strategy.key, Strategy.version).offset(offset).limit(limit)))

@app.post('/api/strategies/{id}/activate', dependencies=AUTH)
def activate(id: str, request: Request, session=SessionDep):
    lock_pipeline(session)
    strategy = session.get(Strategy, id)
    if not strategy or strategy.organisation_id!=request.state.principal.organisation_id:
        raise HTTPException(404, 'strategy not found')
    if strategy.status == 'ARCHIVED':
        raise HTTPException(409, 'archived strategy cannot be activated')
    if strategy.status not in ('APPROVED','DISABLED'):
        raise HTTPException(409, 'strategy must complete backtest and two-person approval before activation')
    previous = list(session.scalars(select(Strategy).where(Strategy.organisation_id==strategy.organisation_id,Strategy.event_type == strategy.event_type, Strategy.status == 'ACTIVE')))
    for old in previous:
        old.status = 'DISABLED'
    session.flush()
    strategy.status = 'ACTIVE'
    audit(session, request.state.principal.username, 'ACTIVATE_STRATEGY', id, {'previous': [s.id for s in previous]})
    return strategy

@app.post('/api/lists/entries', dependencies=AUTH, status_code=201)
def list_create(body: ListIn, request: Request, session=SessionDep):
    lock_pipeline(session)
    entry = ListEntry(**body.model_dump(),organisation_id=request.state.principal.organisation_id)
    session.add(entry)
    session.flush()
    audit(session, request.state.principal.username, 'ADD_BLACKLIST', entry.id, body.model_dump(mode='json'))
    return entry

@app.get('/api/cases', dependencies=AUTH)
def cases(request:Request,limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), session=SessionDep):
    return list(session.scalars(select(RiskCase).where(RiskCase.organisation_id==request.state.principal.organisation_id).order_by(RiskCase.created_at.desc(), RiskCase.id).offset(offset).limit(limit)))

@app.get('/api/cases/{id}', dependencies=AUTH)
def case_detail(id: str,request:Request, session=SessionDep):
    case = session.get(RiskCase, id)
    if not case or case.organisation_id!=request.state.principal.organisation_id:
        raise HTTPException(404, 'case not found')
    from .operations import history
    return {'case': case, 'decision': decision_view(session, session.get(Decision, case.decision_id)), 'history':history(session,id)}

@app.post('/api/cases/{id}/resolve', dependencies=AUTH)
def resolve(id: str, body: ResolutionIn, request: Request, session=SessionDep):
    from .operations import resolve_case
    return resolve_case(session,id,body,request.state.principal)

# Console routes share the same transaction and authentication dependencies.
from .console import install_console
install_console(app, session_dependency, authenticate)

from .operations import install_operations
install_operations(app,session_dependency,authenticate)
