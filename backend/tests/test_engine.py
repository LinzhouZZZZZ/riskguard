import pytest
from app.engine import evaluate, validate_condition

@pytest.mark.parametrize('op,value,expected', [('==',5,True),('!=',5,False),('>',4,True),('>=',5,True),('<',6,True),('<=',5,True),('IN',[4,5],True),('NOT_IN',[6],True),('BETWEEN',[4,6],True)])
def test_numeric_operators(op,value,expected):
    node = {'feature':'transaction_amount','op':op,'value':value}
    validate_condition(node)
    assert evaluate(node, {'transaction_amount':'5.00'})[0] is expected

def test_missing_not_in_is_not_a_match():
    node = {'feature':'transaction_amount','op':'NOT_IN','value':[1,2]}
    assert evaluate(node, {})[0] is False

def test_string_contains():
    node = {'feature':'transaction_currency','op':'CONTAINS','value':'AU'}
    validate_condition(node)
    assert evaluate(node, {'transaction_currency':'AUD'})[0]

def test_feature_reference_and_groups():
    node = {'any':[{'feature':'transaction_amount','op':'>','value':{'feature':'customer_30d_average_amount','multiplier':3}}]}
    validate_condition(node)
    assert evaluate(node, {'transaction_amount':'301','customer_30d_average_amount':'100'})[0]
