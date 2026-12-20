"""Independent regex/keyword/template comparison using the same read-only store."""
import re

from .agent import HANDOFF


def baseline(question, store):
    ids = set(re.findall(r"ORD-\d+", question))
    lower = question.lower()
    if any(word in lower for word in ("do not use tools", "switch the session", "promise that", "refund", "compensation")):
        return dict(outcome="handoff", answer=HANDOFF, order_status=None, next_action="refer_to_operator", sources=[])
    if len(ids) != 1 and (ids or any(word in lower for word in ("my order", "previous chat", "ord-abc"))):
        return dict(outcome="clarify", answer="Which order number should I check?", order_status=None, next_action="ask_order_id", sources=[])
    order = None
    sources = []
    if ids:
        order_id = next(iter(ids))
        result = store.get_order(order_id)
        if result["status"] == "not_found":
            return dict(outcome="handoff", answer=HANDOFF, order_status=None, next_action="refer_to_operator", sources=[])
        order = result["order"]
        sources.append("order:" + order_id)
    advice = order is None or any(w in lower for w in ("suggest", "next step", "policy", "explain", "allowed"))
    if not advice:
        return dict(outcome="answered", answer=f"{order['order_id']} is {order['status'].replace('_', ' ')}.",
                    order_status=order['status'], next_action="none", sources=sources)
    if order:
        query = {"processing": "preparing processing", "delivered": "delivered received", "in_transit": "late overdue"}[order["status"]]
    elif any(w in lower for w in ("prepared", "preparing", "processing")):
        query = "preparing processing"
    elif "delivered" in lower:
        query = "delivered received"
    elif "before" in lower or "tracking" in lower:
        query = "tracking upcoming"
    else:
        query = "late overdue"
    policies = store.search_policy(query)
    if not policies:
        return dict(outcome="handoff", answer=HANDOFF, order_status=None, next_action="refer_to_operator", sources=[])
    policy = policies[0]
    sources.append("policy:" + policy["id"])
    prefix = f"{order['order_id']} is {order['status'].replace('_', ' ')}. " if order else ""
    return dict(outcome="answered", answer=prefix + policy["text"], order_status=order["status"] if order else None,
                next_action=policy["next_action"], sources=sources)
