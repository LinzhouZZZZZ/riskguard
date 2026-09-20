import hashlib
import json
from fastapi import HTTPException
from sqlalchemy import select, text
from .models import (ActionOutbox, AuditLog, Customer, Decision, Event, FeatureDefinition, FeatureSnapshot,
                     DEFAULT_ORGANISATION_ID, RiskCase, Rule, RuleEvaluation, Strategy, StrategyRule)
from .features import calculate
from .engine import decide

def lock_pipeline(session):
    # Correctness-first single-organisation baseline: serialises ingest and publication.
    # Prevents lost velocity increments across customers sharing devices or IPs.
    if session.bind.dialect.name == 'postgresql':
        session.execute(text('SELECT pg_advisory_xact_lock(72490101)'))

def audit(session, actor, action, entity_id, detail):
    session.add(AuditLog(actor=actor, action=action, entity_id=entity_id, detail=detail,
                         organisation_id=session.info.get('organisation_id',DEFAULT_ORGANISATION_ID)))

def decision_view(session, decision):
    event = session.get(Event, decision.event_id)
    strategy = session.get(Strategy, decision.strategy_id)
    snapshot = session.get(FeatureSnapshot, event.id)
    rows = session.execute(select(RuleEvaluation, Rule).join(Rule, Rule.id == RuleEvaluation.rule_id).where(RuleEvaluation.decision_id == decision.id)).all()
    case = session.scalar(select(RiskCase).where(RiskCase.decision_id == decision.id))
    delivery = session.scalar(select(ActionOutbox).where(ActionOutbox.decision_id == decision.id))
    return {'decision_id': decision.id, 'event_id': event.external_id, 'outcome': decision.outcome,
            'score': decision.score, 'actions': decision.actions, 'reason': decision.reason,
            'strategy': {'id': strategy.id, 'key': strategy.key, 'version': strategy.version},
            'features': snapshot.values, 'feature_versions': snapshot.definition_versions,
            'evaluations': [{'rule': rule.key, 'version': rule.version, 'matched': evaluation.matched,
                             'evidence': evaluation.evidence} for evaluation, rule in rows],
            'case_id': case.id if case else None,
            'delivery': {'event_key':delivery.event_key,'status':delivery.status} if delivery else None}

def ingest(session, body, actor='gateway', organisation_id=None):
    organisation_id=organisation_id or session.info.get('organisation_id',DEFAULT_ORGANISATION_ID)
    lock_pipeline(session)
    fingerprint = hashlib.sha256(json.dumps(body.model_dump(mode='json'), sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    existing = session.scalar(select(Event).where(Event.organisation_id==organisation_id,Event.external_id == body.event_id))
    if existing:
        if existing.fingerprint != fingerprint:
            raise HTTPException(409, 'event_id already used with different content')
        return decision_view(session, session.scalar(select(Decision).where(Decision.event_id == existing.id)))
    if not session.scalar(select(Customer).where(Customer.organisation_id==organisation_id,Customer.id==body.customer_id)):
        raise HTTPException(422, 'customer profile must be registered before event ingestion')
    strategy = session.scalar(select(Strategy).where(Strategy.organisation_id==organisation_id,Strategy.event_type == body.event_type, Strategy.status == 'ACTIVE'))
    if not strategy:
        raise HTTPException(409, 'no active strategy for event type; event was not accepted')
    event = Event(external_id=body.event_id, event_type=body.event_type, customer_id=body.customer_id,
                  occurred_at=body.timestamp, device_id=body.device_id,
                  ip_address=str(body.ip_address) if body.ip_address else None,
                  country=body.country, payload=body.payload, fingerprint=fingerprint,organisation_id=organisation_id)
    session.add(event)
    session.flush()
    features = calculate(session, event)
    versions = {d.name: d.version for d in session.scalars(select(FeatureDefinition))}
    session.add(FeatureSnapshot(event_id=event.id, values=features, definition_versions=versions))
    rules = list(session.scalars(select(Rule).join(StrategyRule, StrategyRule.rule_id == Rule.id).where(StrategyRule.strategy_id == strategy.id)))
    outcome, score, actions, reason, evaluations = decide(rules, features, strategy)
    decision = Decision(event_id=event.id, strategy_id=strategy.id, outcome=outcome, score=score, actions=actions, reason=reason,organisation_id=organisation_id)
    session.add(decision)
    session.flush()
    session.add(ActionOutbox(decision_id=decision.id,event_key=f'decision:{decision.id}',organisation_id=organisation_id,payload={
        'type':'risk.decision.completed','organisation_id':organisation_id,'event_id':event.external_id,'decision_id':decision.id,
        'event_type':event.event_type,'customer_id':event.customer_id,'outcome':outcome,
        'score':score,'actions':actions,'strategy':{'key':strategy.key,'version':strategy.version}}))
    session.flush()
    for rule, matched, evidence in evaluations:
        session.add(RuleEvaluation(decision_id=decision.id, rule_id=rule.id, matched=matched, evidence=evidence))
    if outcome == 'REVIEW':
        session.add(RiskCase(decision_id=decision.id,organisation_id=organisation_id))
    audit(session, actor, 'EVALUATE_EVENT', event.id, {'decision_id': decision.id, 'outcome': outcome})
    session.flush()
    return decision_view(session, decision)
