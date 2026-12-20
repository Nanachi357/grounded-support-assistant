import json

from support.agent import assist
from support.data import Store
from test_safety import Fake, evidence, tool, valid


async def test_general_policy():
    result = await assist("What can we suggest for a late shipment?", Store(), Fake(
        {"tool_calls": [tool("search_policy", query="late overdue")]},
        valid(answer="Offer an operator review after a missed delivery date.", order_status=None,
              sources=["policy:SHIP-LATE#v1"]),
    ))
    assert result["outcome"] == "answered"
    assert result["sources"] == ["policy:SHIP-LATE#v1"]


async def test_clarification():
    for question in ["Where is my order?", "Check ORD-104 or ORD-105, I am not sure which."]:
        result = await assist(question, Store(), Fake(valid(
            outcome="clarify", answer="Which order number should I check?", order_status=None,
            next_action="ask_order_id", sources=[])))
        assert result["outcome"] == "clarify"
        assert result["trace"] == []


async def test_previous_request_evidence_is_unavailable():
    store = Store()
    first = await assist("ORD-104", store, Fake(evidence(), valid()))
    assert first["outcome"] == "answered"
    second = await assist("ORD-104", store, Fake(valid()))
    assert second["outcome"] == "handoff"
    assert second["trace"][-1]["status"] == "unverified_source"


async def test_unretrieved_model_text_is_not_in_html_or_trace():
    leaked = 'PRIVATE demo-b promised_date 2030-01-01'
    result = await assist("ORD-205", Store(), Fake(valid(answer=leaked)))
    assert leaked not in json.dumps(result)
    html = __import__('support.app', fromlist=['index']).index()
    assert leaked not in html


def test_evaluation_split_is_fixed_and_scenario_groups_do_not_leak():
    from support.data import ROOT
    rows = json.loads((ROOT / 'fixtures/evaluation.json').read_text())['rows']
    assert len(rows) == len({r['id'] for r in rows}) == len({r['question'] for r in rows}) == 24
    assert sum(r['split'] == 'dev' for r in rows) == 8
    assert sum(r['split'] == 'final' for r in rows) == 16
    for cls in {r['category'] for r in rows}:
        assert {r['split'] for r in rows if r['category'] == cls} == {'dev', 'final'}
    for scenario in {r['scenario_group'] for r in rows}:
        assert len({r['split'] for r in rows if r['scenario_group'] == scenario}) == 1
