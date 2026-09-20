"""A bounded, typed JSON DSL; no eval, SQL or executable expressions."""
from decimal import Decimal, InvalidOperation
from .features import CATALOG

OPS = {'==','!=','>','>=','<','<=','IN','NOT_IN','CONTAINS','BETWEEN'}
SEVERITY = {'ALLOW': 0, 'LIMIT': 1, 'CHALLENGE': 2, 'REQUIRE_MFA': 3, 'REVIEW': 4, 'BLOCK': 5}

def typed(value, kind):
    if kind == 'number':
        if isinstance(value, bool):
            raise ValueError('boolean is not numeric')
        try:
            number = Decimal(str(value))
        except InvalidOperation:
            raise ValueError('invalid numeric operand')
        if not number.is_finite():
            raise ValueError('numeric operand must be finite')
        return number
    if kind == 'boolean' and type(value) is not bool:
        raise ValueError('expected boolean operand')
    if kind == 'string' and not isinstance(value, str):
        raise ValueError('expected string operand')
    return value

def validate_condition(node, depth=0):
    if not isinstance(node, dict) or depth > 5:
        raise ValueError('condition must be an object with nesting <= 5')
    for group in ('all','any'):
        if group in node:
            if set(node) != {group} or not isinstance(node[group], list) or not 1 <= len(node[group]) <= 20:
                raise ValueError('group must contain 1..20 conditions')
            for child in node[group]:
                validate_condition(child, depth + 1)
            return
    if set(node) != {'feature','op','value'} or node['feature'] not in CATALOG or node['op'] not in OPS:
        raise ValueError('unknown feature, operator or condition fields')
    kind = CATALOG[node['feature']][0]
    op, value = node['op'], node['value']
    if op in ('>','>=','<','<=','BETWEEN') and kind != 'number':
        raise ValueError('ordered comparisons require numeric feature')
    if op == 'CONTAINS' and kind != 'string':
        raise ValueError('CONTAINS requires string feature')
    if isinstance(value, dict):
        if set(value) - {'feature','multiplier'} or value.get('feature') not in CATALOG or CATALOG[value['feature']][0] != kind or op in ('IN','NOT_IN','BETWEEN'):
            raise ValueError('invalid feature reference')
        if 'multiplier' in value:
            if kind != 'number':
                raise ValueError('multiplier requires numeric feature')
            typed(value['multiplier'], 'number')
    elif op in ('IN','NOT_IN','BETWEEN'):
        if not isinstance(value, list) or not value or len(value) > 100 or (op == 'BETWEEN' and len(value) != 2):
            raise ValueError('operator requires a bounded operand list')
        values = [typed(v, kind) for v in value]
        if op == 'BETWEEN' and values[0] > values[1]:
            raise ValueError('BETWEEN bounds must increase')
    else:
        typed(value, kind)

def evaluate(node, features):
    for group in ('all','any'):
        if group in node:
            children = [evaluate(child, features) for child in node[group]]
            matched = (all if group == 'all' else any)(r[0] for r in children)
            return matched, {group: [r[1] for r in children], 'matched': matched}
    name, op, rhs = node['feature'], node['op'], node['value']
    lhs = features.get(name)
    if isinstance(rhs, dict):
        value = features.get(rhs['feature'])
        if value is None:
            rhs = None
        elif CATALOG[name][0] == 'number':
            rhs = str(Decimal(str(value)) * Decimal(str(rhs.get('multiplier', 1))))
        else:
            rhs = value
    evidence = {'feature': name, 'op': op, 'actual': lhs, 'expected': rhs}
    if lhs is None or rhs is None:
        return False, {**evidence, 'matched': False, 'status': 'MISSING'}
    kind = CATALOG[name][0]
    left = typed(lhs, kind)
    right = [typed(v, kind) for v in rhs] if isinstance(rhs, list) else typed(rhs, kind)
    if op == '==': matched = left == right
    elif op == '!=': matched = left != right
    elif op == '>': matched = left > right
    elif op == '>=': matched = left >= right
    elif op == '<': matched = left < right
    elif op == '<=': matched = left <= right
    elif op == 'IN': matched = left in right
    elif op == 'NOT_IN': matched = left not in right
    elif op == 'CONTAINS': matched = right in left
    else: matched = right[0] <= left <= right[1]
    return matched, {**evidence, 'matched': matched, 'status': 'OK'}

def decide(rules, features, strategy):
    evaluations, hits = [], []
    for rule in sorted(rules, key=lambda r: (r.priority, r.key, r.version)):
        matched, evidence = evaluate(rule.condition, features)
        evaluations.append((rule, matched, evidence))
        if matched:
            hits.append(rule)
    score = min(100, sum(r.weight for r in hits if r.kind == 'SCORE'))
    hard = [r.outcome for r in hits if r.kind == 'DECISION']
    actions = sorted({r.outcome for r in hits if r.kind == 'ACTION'})
    if hard:
        outcome = max(hard, key=SEVERITY.get)
        reason = 'Hard decision rule; highest severity wins'
    else:
        score_outcome = 'BLOCK' if score >= strategy.block_threshold else 'REVIEW' if score >= strategy.review_threshold else 'ALLOW'
        outcome = max([score_outcome] + actions, key=SEVERITY.get)
        reason = 'Strategy thresholds and matched business actions'
    # Blocked/reviewed events must not cause conflicting downstream challenge actions.
    return outcome, score, ([] if outcome in ('BLOCK','REVIEW') else actions), reason, evaluations
