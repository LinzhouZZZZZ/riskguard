"""Feature implementation v1: event-time windows over previously received events."""
from datetime import timedelta, timezone
from decimal import Decimal
import os
from sqlalchemy import select
from .models import Customer, Event, FeatureSnapshot, FxRate, ListEntry, now

BASE_CURRENCY = os.getenv('RISKGUARD_BASE_CURRENCY', 'AUD').upper()
FX_MAX_AGE_HOURS = int(os.getenv('RISKGUARD_FX_MAX_AGE_HOURS', '96'))

CATALOG = {
    'transaction_amount': ('number', 'Current amount; null for non-payment events'),
    'transaction_currency': ('string', 'Current payment currency'),
    'transaction_amount_base': ('number', 'Current amount converted to workspace base currency at event time'),
    'base_currency': ('string', 'Workspace currency used by absolute monetary rules'),
    'fx_rate': ('number', 'Base-currency units per one original-currency unit'),
    'fx_rate_as_of': ('string', 'Effective time of the saved FX rate'),
    'fx_rate_source': ('string', 'Source of the saved FX rate'),
    'fx_conversion_status': ('string', 'OK, STALE, MISSING or NOT_APPLICABLE'),
    'account_age_days': ('number', 'Age at event time from trusted customer profile'),
    'transaction_count_10m': ('number', 'Customer payment count in [t-10m,t], includes current payment'),
    'transaction_count_24h': ('number', 'Customer payment count in [t-24h,t], includes current payment'),
    'customer_30d_average_amount': ('number', 'Prior received same-currency payments in [t-30d,t]; excludes current'),
    'customer_30d_average_amount_base': ('number', 'Prior received payments normalized to base currency in [t-30d,t]'),
    'failed_payment_count_24h': ('number', 'Customer payment failures in [t-24h,t], includes current failure'),
    'failed_login_count_10m': ('number', 'Customer failed logins in [t-10m,t], includes current failure'),
    'device_account_count': ('number', 'Distinct customers observed on current device in 30d including current'),
    'is_new_device': ('boolean', 'No observation of customer/device in prior received 30d history; null if absent'),
    'ip_country_match': ('boolean', 'Current event country versus trusted customer country; null if absent'),
    'customer_blacklisted': ('boolean', 'Active customer list match at evaluation time'),
    'device_blacklisted': ('boolean', 'Active device list match at evaluation time'),
    'ip_blacklisted': ('boolean', 'Active IP list match at evaluation time'),
    'registration_count_ip_1h': ('number', 'Registrations on current IP in 1h including current; null if no IP'),
    'coupon_claim_count_24h': ('number', 'Customer coupon claims in 24h including current'),
}

def fx_rate_at(session, currency, at, organisation_id=None):
    if not currency:
        return None, None, None, 'NOT_APPLICABLE'
    if currency == BASE_CURRENCY:
        return Decimal('1'), utc(at), 'IDENTITY', 'OK'
    record = session.scalar(select(FxRate).where(
        FxRate.organisation_id == (organisation_id or session.info.get('organisation_id')),
        FxRate.base_currency == BASE_CURRENCY,
        FxRate.currency == currency,
        FxRate.effective_at <= utc(at),
    ).order_by(FxRate.effective_at.desc(), FxRate.id.desc()).limit(1))
    if not record:
        return None, None, None, 'MISSING'
    effective_at = utc(record.effective_at)
    status = 'STALE' if utc(at) - effective_at > timedelta(hours=FX_MAX_AGE_HOURS) else 'OK'
    return Decimal(record.rate), effective_at, record.source, status

def decimal_text(value):
    return format(value.quantize(Decimal('0.000001')), 'f')

def utc(dt):
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)

def calculate(session, event):
    t = utc(event.occurred_at)
    customer = session.scalar(select(Customer).where(Customer.organisation_id==event.organisation_id,Customer.id==event.customer_id))
    # Index-backed bounded history; replace with aggregate providers for high-volume tenants.
    prior = list(session.scalars(select(Event).where(
        Event.organisation_id==event.organisation_id,Event.customer_id == event.customer_id, Event.id != event.id,
        Event.occurred_at >= t - timedelta(days=30), Event.occurred_at <= t)))
    all_events = prior + [event]
    def count(kind, delta, predicate=lambda e: True):
        return sum(e.event_type == kind and utc(e.occurred_at) >= t - delta and predicate(e) for e in all_events)
    amounts = [Decimal(e.payload['amount']) for e in prior
               if e.event_type == 'PAYMENT_CREATED' and e.payload['currency'] == event.payload.get('currency')]
    normalized_amounts = []
    for previous in prior:
        if previous.event_type != 'PAYMENT_CREATED':
            continue
        snapshot = session.get(FeatureSnapshot, previous.id)
        saved = snapshot.values.get('transaction_amount_base') if snapshot else None
        saved_status = snapshot.values.get('fx_conversion_status') if snapshot else None
        if saved is not None and saved_status == 'OK':
            normalized_amounts.append(Decimal(str(saved)))
            continue
        rate, _, _, status = fx_rate_at(session, previous.payload.get('currency'), previous.occurred_at,event.organisation_id)
        if rate is not None and status == 'OK':
            normalized_amounts.append(Decimal(previous.payload['amount']) * rate)
    def related(column, value, delta):
        if value is None:
            return []
        return list(session.scalars(select(Event).where(Event.organisation_id==event.organisation_id,column == value, Event.id != event.id,
                    Event.occurred_at >= t - delta, Event.occurred_at <= t)))
    device_history = related(Event.device_id, event.device_id, timedelta(days=30))
    ip_history = related(Event.ip_address, event.ip_address, timedelta(hours=1))
    currency = event.payload.get('currency') if event.event_type in ('PAYMENT_CREATED','PAYMENT_FAILED') else None
    rate, rate_time, rate_source, conversion_status = fx_rate_at(session, currency, t,event.organisation_id)
    amount = Decimal(event.payload['amount']) if currency else None
    amount_base = amount * rate if amount is not None and rate is not None else None
    result = {
        'transaction_amount': event.payload.get('amount'),
        'transaction_currency': event.payload.get('currency'),
        'transaction_amount_base': decimal_text(amount_base) if amount_base is not None else None,
        'base_currency': BASE_CURRENCY if currency else None,
        'fx_rate': decimal_text(rate) if rate is not None else None,
        'fx_rate_as_of': rate_time.isoformat() if rate_time else None,
        'fx_rate_source': rate_source,
        'fx_conversion_status': conversion_status,
        'account_age_days': max(0, (t - utc(customer.registered_at)).days),
        'transaction_count_10m': count('PAYMENT_CREATED', timedelta(minutes=10)),
        'transaction_count_24h': count('PAYMENT_CREATED', timedelta(days=1)),
        'customer_30d_average_amount': str(sum(amounts) / len(amounts)) if amounts else None,
        'customer_30d_average_amount_base': decimal_text(sum(normalized_amounts) / len(normalized_amounts)) if normalized_amounts else None,
        'failed_payment_count_24h': count('PAYMENT_FAILED', timedelta(days=1)),
        'failed_login_count_10m': count('LOGIN_ATTEMPT', timedelta(minutes=10), lambda e: e.payload.get('success') is False),
        'device_account_count': len({e.customer_id for e in device_history} | {event.customer_id}) if event.device_id else None,
        'is_new_device': not any(e.device_id == event.device_id for e in prior) if event.device_id else None,
        'ip_country_match': event.country == customer.country if event.country else None,
        'registration_count_ip_1h': sum(e.event_type == 'USER_REGISTERED' for e in ip_history + [event]) if event.ip_address else None,
        'coupon_claim_count_24h': count('COUPON_CLAIMED', timedelta(days=1)),
    }
    for kind, value in [('customer', event.customer_id), ('device', event.device_id), ('ip', event.ip_address)]:
        entry = session.scalar(select(ListEntry).where(ListEntry.organisation_id==event.organisation_id,ListEntry.entity_type == kind, ListEntry.value == value, ListEntry.enabled.is_(True))) if value else None
        result[f'{kind}_blacklisted'] = bool(entry and (entry.expires_at is None or utc(entry.expires_at) > now()))
    return result
