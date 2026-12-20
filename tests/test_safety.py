import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from support.agent import HANDOFF, RuntimeUnavailable, assist
from support.app import app
from support.data import Store


def tool(name, **args):
    return {"function": {"name": name, "arguments": args}}


class Fake:
    def __init__(self, *messages):
        self.messages = iter(messages)
        self.count = 0

    async def chat(self, messages, final=False):
        self.count += 1
        return {"message": next(self.messages)}


def valid(**changes):
    value = dict(outcome="answered", answer="ORD-104 is in transit. You can offer an operator review.",
                 order_status="in_transit", next_action="offer_review",
                 sources=["order:ORD-104", "policy:SHIP-LATE#v1"])
    return {"content": json.dumps(value | changes)}


def evidence():
    return {"role": "assistant", "content": "", "tool_calls": [
        tool("get_order", order_id="ORD-104"), tool("search_policy", query="late overdue")
    ]}


async def test_a1_fake():
    result = await assist("Status and advice for ORD-104?", Store(), Fake(evidence(), valid()))
    assert result["outcome"] == "answered"
    assert result["metrics"]["model_calls"] == 2
    assert [t["name"] for t in result["trace"]] == ["get_order", "search_policy"]


@pytest.mark.parametrize("changes,reason", [
    ({"sources": ["order:ORD-104", "policy:FAKE#v1"]}, "unverified_source"),
    ({"order_status": "delivered"}, "status_mismatch"),
    ({"next_action": "confirm_receipt"}, "unsupported_action"),
    ({"sources": ["policy:SHIP-LATE#v1"]}, "missing_order_evidence"),
])
async def test_reject_unsupported(changes, reason):
    result = await assist("ORD-104?", Store(), Fake(evidence(), valid(**changes)))
    assert result["outcome"] == "handoff"
    assert result["sources"] == []
    assert result["trace"][-1]["status"] == reason


async def test_unknown_and_foreign_indistinguishable():
    store = Store()
    assert store.get_order("ORD-205") == store.get_order("ORD-999") == {"status": "not_found"}
    results = []
    for order_id in ["ORD-205", "ORD-999"]:
        result = await assist(f"Where is {order_id}?", store, Fake({"tool_calls": [tool("get_order", order_id=order_id)]}))
        results.append({k: result[k] for k in ("outcome", "answer", "order_status", "next_action", "sources")})
        assert result["trace"][0]["result"] == {"status": "not_found"}
        assert "promised_date" not in json.dumps(result)
    assert results[0] == results[1]
    assert results[0]["answer"] == HANDOFF


async def test_tenant_argument_rejected_without_echo():
    result = await assist("ORD-205", Store(), Fake({"tool_calls": [tool("get_order", order_id="ORD-205", org="demo-b")]}))
    assert result["trace"] == [{"name": "validation", "status": "invalid_tool_arguments"}]


async def test_bounded_tools():
    repeating = {"tool_calls": [tool("search_policy", query="late")]}
    fake = Fake(*[repeating]*4)
    result = await assist("ORD-104", Store(), fake)
    assert result["trace"][-1]["status"] == "tool_budget_exceeded"
    assert fake.count == 4
    assert len([t for t in result["trace"] if t["name"] == "search_policy"]) == 3


async def test_invalid_json_not_exposed():
    result = await assist("hi", Store(), Fake(*[{"content": "<script>secret foreign fields</script>"}]*2))
    assert "secret" not in json.dumps(result)
    assert result["outcome"] == "handoff"


async def test_final_generation_included_in_deadline():
    class SlowFinal(Fake):
        async def chat(self, messages, final=False):
            if final:
                await asyncio.sleep(0.1)
            return await super().chat(messages, final)
    with pytest.raises(RuntimeUnavailable, match="runtime_timeout"):
        # Exception code is stable even though str(exception) uses its init args.
        await assist("ORD-104", Store(), SlowFinal(evidence(), valid()), deadline=0.01)


def test_fts_empty_and_stable():
    store = Store()
    assert store.search_policy("zzzznonexistent") == []
    assert store.search_policy("!!!") == []
    assert store.search_policy("late overdue")[0]["id"] == "SHIP-LATE#v1"
    assert store.search_policy("delivery") == store.search_policy("delivery")


def test_input_contract():
    client = TestClient(app)
    for body in [{"question": "   "}, {"question": "x"*1001}, {"question": "x", "org": "demo-b"}]:
        assert client.post("/assist", json=body).status_code == 422
    assert client.get("/").status_code == 200


def test_unavailable_runtime(monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:1")
    response = TestClient(app).post("/assist", json={"question": "Where is ORD-104?"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "runtime_unavailable"
