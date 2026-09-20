"""Relational records. Published rule/strategy contents are immutable in the API."""
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4
from sqlalchemy import (JSON, Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint,
                        Index, Integer, Numeric, String, Text, UniqueConstraint, text)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

def now():
    return datetime.now(timezone.utc)

class Base(DeclarativeBase):
    pass

J = JSON().with_variant(JSONB(), "postgresql")
DEFAULT_ORGANISATION_ID = '00000000-0000-0000-0000-000000000001'

class Organisation(Base):
    __tablename__ = 'organisations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

class Record:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    organisation_id: Mapped[str] = mapped_column(ForeignKey('organisations.id'), default=DEFAULT_ORGANISATION_ID,
                                                  server_default=DEFAULT_ORGANISATION_ID, index=True)

class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    country: Mapped[str] = mapped_column(String(2))
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    organisation_id: Mapped[str] = mapped_column(ForeignKey('organisations.id'), primary_key=True,
                                                  default=DEFAULT_ORGANISATION_ID, server_default=DEFAULT_ORGANISATION_ID,
                                                  index=True)

class Event(Record, Base):
    __tablename__ = "events"
    external_id: Mapped[str] = mapped_column(String(128))
    event_type: Mapped[str] = mapped_column(String(32))
    customer_id: Mapped[str] = mapped_column(String(128))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    device_id: Mapped[str | None] = mapped_column(String(128))
    ip_address: Mapped[str | None] = mapped_column(String(45))
    country: Mapped[str | None] = mapped_column(String(2))
    payload: Mapped[dict] = mapped_column(J)
    fingerprint: Mapped[str] = mapped_column(String(64))
    __table_args__ = (
        CheckConstraint("event_type IN ('PAYMENT_CREATED','LOGIN_ATTEMPT','USER_REGISTERED','PAYMENT_FAILED','PASSWORD_RESET','COUPON_CLAIMED')"),
        Index("ix_event_customer_time", "organisation_id", "customer_id", "occurred_at"),
        Index("ix_event_device_time", "organisation_id", "device_id", "occurred_at"),
        Index("ix_event_ip_time", "organisation_id", "ip_address", "occurred_at"),
        UniqueConstraint('organisation_id','external_id'),
        ForeignKeyConstraint(['organisation_id','customer_id'],['customers.organisation_id','customers.id']),
    )

class FeatureDefinition(Base):
    __tablename__ = "feature_definitions"
    name: Mapped[str] = mapped_column(String(80), primary_key=True)
    data_type: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(String(500))
    version: Mapped[int] = mapped_column(Integer, default=1)

class FeatureSnapshot(Base):
    __tablename__ = "feature_snapshots"
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id"), primary_key=True)
    values: Mapped[dict] = mapped_column(J)
    definition_versions: Mapped[dict] = mapped_column(J)
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

class Rule(Record, Base):
    __tablename__ = "rule_versions"
    key: Mapped[str] = mapped_column(String(80))
    version: Mapped[int] = mapped_column(Integer)
    event_type: Mapped[str] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(16))
    condition: Mapped[dict] = mapped_column(J)
    weight: Mapped[int] = mapped_column(Integer, default=0)
    outcome: Mapped[str | None] = mapped_column(String(20))
    priority: Mapped[int] = mapped_column(Integer, default=100)
    __table_args__ = (UniqueConstraint("organisation_id","key", "version"), CheckConstraint("version > 0"),
                      CheckConstraint("weight >= 0 AND weight <= 100"),
                      CheckConstraint("kind IN ('SCORE','DECISION','ACTION')"))

class Strategy(Record, Base):
    __tablename__ = "strategy_versions"
    key: Mapped[str] = mapped_column(String(80))
    version: Mapped[int] = mapped_column(Integer)
    event_type: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), default="DRAFT")
    review_threshold: Mapped[int] = mapped_column(Integer, default=40)
    block_threshold: Mapped[int] = mapped_column(Integer, default=70)
    requested_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'))
    requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approval_note: Mapped[str | None] = mapped_column(String(1000))
    __table_args__ = (
        UniqueConstraint("organisation_id","key", "version"), CheckConstraint("version > 0"),
        CheckConstraint("status IN ('DRAFT','TESTING','APPROVAL_PENDING','APPROVED','ACTIVE','DISABLED','ARCHIVED')"),
        CheckConstraint("review_threshold > 0 AND block_threshold > review_threshold AND block_threshold <= 100"),
        Index("uq_active_strategy_event", "organisation_id", "event_type", unique=True,
              postgresql_where=text("status = 'ACTIVE'"), sqlite_where=text("status = 'ACTIVE'")),
    )

class StrategyRule(Base):
    __tablename__ = "strategy_rules"
    strategy_id: Mapped[str] = mapped_column(ForeignKey("strategy_versions.id"), primary_key=True)
    rule_id: Mapped[str] = mapped_column(ForeignKey("rule_versions.id"), primary_key=True)

class Decision(Record, Base):
    __tablename__ = "decisions"
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id"), unique=True)
    strategy_id: Mapped[str] = mapped_column(ForeignKey("strategy_versions.id"))
    outcome: Mapped[str] = mapped_column(String(20))
    score: Mapped[int] = mapped_column(Integer)
    actions: Mapped[list] = mapped_column(J)
    reason: Mapped[str] = mapped_column(String(500))
    __table_args__ = (CheckConstraint("score BETWEEN 0 AND 100"),
                     CheckConstraint("outcome IN ('ALLOW','REVIEW','BLOCK','CHALLENGE','LIMIT','REQUIRE_MFA')"))

class RuleEvaluation(Base):
    __tablename__ = "rule_evaluations"
    decision_id: Mapped[str] = mapped_column(ForeignKey("decisions.id"), primary_key=True)
    rule_id: Mapped[str] = mapped_column(ForeignKey("rule_versions.id"), primary_key=True)
    matched: Mapped[bool] = mapped_column(Boolean)
    evidence: Mapped[dict] = mapped_column(J)

class RiskCase(Record, Base):
    __tablename__ = "cases"
    decision_id: Mapped[str] = mapped_column(ForeignKey("decisions.id"), unique=True)
    status: Mapped[str] = mapped_column(String(16), default="OPEN")
    resolution: Mapped[str | None] = mapped_column(String(32))
    reason: Mapped[str | None] = mapped_column(String(2000))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assigned_to: Mapped[str | None] = mapped_column(ForeignKey('users.id'))
    priority: Mapped[str] = mapped_column(String(12), default='NORMAL', server_default='NORMAL')
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default='1')
    __table_args__ = (CheckConstraint("status IN ('OPEN','ASSIGNED','IN_REVIEW','ESCALATED','RESOLVED','CLOSED')"),)

class ListEntry(Record, Base):
    __tablename__ = "list_entries"
    entity_type: Mapped[str] = mapped_column(String(16))
    value: Mapped[str] = mapped_column(String(128))
    reason: Mapped[str] = mapped_column(String(1000))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (UniqueConstraint("organisation_id","entity_type", "value"), CheckConstraint("entity_type IN ('customer','device','ip')"))

class FxRate(Record, Base):
    __tablename__ = "fx_rates"
    base_currency: Mapped[str] = mapped_column(String(3))
    currency: Mapped[str] = mapped_column(String(3))
    rate: Mapped[Decimal] = mapped_column(Numeric(30, 12))
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(80))
    __table_args__ = (
        UniqueConstraint("organisation_id","base_currency", "currency", "effective_at"),
        CheckConstraint("rate > 0"),
        Index("ix_fx_rate_lookup", "organisation_id", "base_currency", "currency", "effective_at"),
    )

class AuditLog(Record, Base):
    __tablename__ = "audit_logs"
    actor: Mapped[str] = mapped_column(String(80))
    action: Mapped[str] = mapped_column(String(80))
    entity_id: Mapped[str] = mapped_column(String(128))
    detail: Mapped[dict] = mapped_column(J)

class User(Record, Base):
    __tablename__ = 'users'
    username: Mapped[str] = mapped_column(String(80), unique=True)
    display_name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(512))
    role: Mapped[str] = mapped_column(String(16))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (CheckConstraint("role IN ('ADMIN','MANAGER','ANALYST')"),)

class UserSession(Base):
    __tablename__ = 'user_sessions'
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)

class IntegrationCredential(Record, Base):
    __tablename__ = 'integration_credentials'
    name: Mapped[str] = mapped_column(String(100))
    key_prefix: Mapped[str] = mapped_column(String(20))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'))
    __table_args__ = (UniqueConstraint('organisation_id','name'),)

class WebhookEndpoint(Record, Base):
    __tablename__ = 'webhook_endpoints'
    url: Mapped[str] = mapped_column(String(2048))
    secret_ciphertext: Mapped[str] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=now,onupdate=now)
    updated_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'))
    __table_args__ = (UniqueConstraint('organisation_id'),)

class CaseActivity(Record, Base):
    __tablename__ = 'case_activities'
    case_id: Mapped[str] = mapped_column(ForeignKey('cases.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    action: Mapped[str] = mapped_column(String(32))
    detail: Mapped[dict] = mapped_column(J)

class BacktestRun(Record, Base):
    __tablename__ = 'backtest_runs'
    strategy_id: Mapped[str] = mapped_column(ForeignKey('strategy_versions.id'))
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict] = mapped_column(J)

class FraudLabel(Record, Base):
    __tablename__ = 'fraud_labels'
    event_id: Mapped[str] = mapped_column(ForeignKey('events.id'), unique=True)
    label: Mapped[str] = mapped_column(String(16))
    source: Mapped[str] = mapped_column(String(32))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actor_id: Mapped[str | None] = mapped_column(ForeignKey('users.id'))
    loss_amount_base: Mapped[Decimal | None] = mapped_column(Numeric(30, 6))
    reason: Mapped[str] = mapped_column(String(2000))
    current_revision: Mapped[int] = mapped_column(Integer, default=1, server_default='1')
    __table_args__ = (
        CheckConstraint("label IN ('FRAUD','LEGITIMATE')"),
        CheckConstraint("source IN ('CASE','CHARGEBACK','CUSTOMER_REPORT','MANUAL','IMPORT')"),
        CheckConstraint('loss_amount_base IS NULL OR loss_amount_base >= 0'),
        Index('ix_fraud_label_observed', 'observed_at'),
    )

class FraudLabelRevision(Record, Base):
    __tablename__ = 'fraud_label_revisions'
    label_id: Mapped[str] = mapped_column(ForeignKey('fraud_labels.id'))
    event_id: Mapped[str] = mapped_column(ForeignKey('events.id'))
    revision: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(16))
    source: Mapped[str] = mapped_column(String(32))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actor_id: Mapped[str | None] = mapped_column(ForeignKey('users.id'))
    loss_amount_base: Mapped[Decimal | None] = mapped_column(Numeric(30, 6))
    reason: Mapped[str] = mapped_column(String(2000))
    __table_args__ = (
        UniqueConstraint('label_id','revision'),
        CheckConstraint("label IN ('FRAUD','LEGITIMATE')"),
        CheckConstraint("source IN ('CASE','CHARGEBACK','CUSTOMER_REPORT','MANUAL','IMPORT')"),
        CheckConstraint('loss_amount_base IS NULL OR loss_amount_base >= 0'),
    )

class ActionOutbox(Record, Base):
    __tablename__ = 'action_outbox'
    decision_id: Mapped[str] = mapped_column(ForeignKey('decisions.id'), unique=True)
    event_key: Mapped[str] = mapped_column(String(128), unique=True)
    status: Mapped[str] = mapped_column(String(16), default='PENDING')
    payload: Mapped[dict] = mapped_column(J)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(1000))
    __table_args__ = (
        CheckConstraint("status IN ('PENDING','DELIVERED','FAILED','DEAD')"),
        CheckConstraint('attempts >= 0'),
        Index('ix_action_outbox_delivery', 'status', 'next_attempt_at'),
    )
