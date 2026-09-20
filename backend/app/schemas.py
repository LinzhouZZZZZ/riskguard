from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import ipaddress
import json
from typing import Literal
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, IPvAnyAddress, model_validator

EventType = Literal['PAYMENT_CREATED','LOGIN_ATTEMPT','USER_REGISTERED','PAYMENT_FAILED','PASSWORD_RESET','COUPON_CLAIMED']
Outcome = Literal['ALLOW','REVIEW','BLOCK','CHALLENGE','LIMIT','REQUIRE_MFA']

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

class EventIn(StrictModel):
    event_id: str = Field(min_length=1, max_length=128)
    event_type: EventType
    customer_id: str = Field(min_length=1, max_length=128)
    timestamp: AwareDatetime
    device_id: str | None = Field(default=None, min_length=1, max_length=128)
    ip_address: IPvAnyAddress | None = None
    country: str | None = Field(default=None, pattern=r'^[A-Z]{2}$')
    payload: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_payload(self):
        try:
            if len(json.dumps(self.payload, allow_nan=False)) > 65536:
                raise ValueError('payload exceeds 64KB')
        except (TypeError, ValueError):
            raise ValueError('payload must be finite JSON within 64KB')
        self.timestamp = self.timestamp.astimezone(timezone.utc)
        if self.timestamp > datetime.now(timezone.utc) + timedelta(seconds=30):
            raise ValueError("timestamp is in the future")
        if self.event_type in ('PAYMENT_CREATED', 'PAYMENT_FAILED'):
            try:
                amount = Decimal(str(self.payload.get('amount')))
                if not amount.is_finite() or amount <= 0 or amount > Decimal('1e12'):
                    raise ValueError('amount must be positive, finite and <= 1e12')
                if amount.as_tuple().exponent < -2:
                    raise ValueError('amount supports at most two decimal places')
            except (InvalidOperation, TypeError):
                raise ValueError('payment requires a valid amount')
            currency = self.payload.get('currency', '')
            if not isinstance(currency, str) or len(currency) != 3 or not currency.isascii() or not currency.isupper() or not currency.isalpha():
                raise ValueError('payment requires uppercase ISO-style currency')
            self.payload['amount'] = format(amount, '.2f')
        if self.event_type == 'LOGIN_ATTEMPT' and type(self.payload.get('success')) is not bool:
            raise ValueError('login requires boolean success')
        return self

class CustomerIn(StrictModel):
    id: str = Field(min_length=1, max_length=128)
    country: str = Field(pattern=r'^[A-Z]{2}$')
    registered_at: AwareDatetime

class RuleIn(StrictModel):
    key: str = Field(min_length=1, max_length=80)
    version: int = Field(ge=1)
    event_type: EventType
    kind: Literal['SCORE','DECISION','ACTION']
    condition: dict
    weight: int = Field(default=0, ge=0, le=100)
    outcome: Outcome | None = None
    priority: int = Field(default=100, ge=0)

    @model_validator(mode='after')
    def consistent_effect(self):
        if self.kind == 'SCORE' and (self.outcome is not None or self.weight == 0):
            raise ValueError('SCORE requires positive weight and no outcome')
        if self.kind != 'SCORE' and (self.outcome is None or self.weight != 0):
            raise ValueError('DECISION/ACTION requires outcome and zero weight')
        if self.kind == 'ACTION' and self.outcome not in ('REQUIRE_MFA','CHALLENGE','LIMIT'):
            raise ValueError('unsupported business action')
        return self

class StrategyIn(StrictModel):
    key: str = Field(min_length=1, max_length=80)
    version: int = Field(ge=1)
    event_type: EventType
    rule_ids: list[str] = Field(min_length=1, max_length=100)
    review_threshold: int = Field(default=40, ge=1, le=99)
    block_threshold: int = Field(default=70, ge=2, le=100)

    @model_validator(mode='after')
    def valid_thresholds(self):
        if self.review_threshold >= self.block_threshold or len(set(self.rule_ids)) != len(self.rule_ids):
            raise ValueError('thresholds must increase; rule ids must be unique')
        return self

class ListIn(StrictModel):
    entity_type: Literal['customer','device','ip']
    value: str = Field(min_length=1, max_length=128)
    reason: str = Field(min_length=1, max_length=1000)
    expires_at: AwareDatetime | None = None

    @model_validator(mode='after')
    def normalize_value(self):
        if self.entity_type == 'ip':
            self.value = str(ipaddress.ip_address(self.value))
        return self

class FxRateIn(StrictModel):
    base_currency: str = Field(pattern=r'^[A-Z]{3}$')
    currency: str = Field(pattern=r'^[A-Z]{3}$')
    rate: Decimal = Field(gt=0, max_digits=30, decimal_places=12)
    effective_at: AwareDatetime
    source: str = Field(min_length=1, max_length=80)

    @model_validator(mode='after')
    def normalize_rate(self):
        if not self.rate.is_finite():
            raise ValueError('FX rate must be finite')
        self.effective_at = self.effective_at.astimezone(timezone.utc)
        return self

class ResolutionIn(StrictModel):
    expected_revision: int | None = Field(default=None, ge=1)
    resolution: Literal['CONFIRMED_FRAUD','FALSE_POSITIVE','APPROVED','BLOCKED']
    reason: str = Field(min_length=1, max_length=2000)

    @model_validator(mode='after')
    def nonempty_reason(self):
        if not self.reason.strip():
            raise ValueError('resolution reason must not be blank')
        return self
