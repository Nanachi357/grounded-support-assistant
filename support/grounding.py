"""Request identity and generation constraints, independent of model compliance."""
import re
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field
from datetime import date
from .contracts import Draft
from .data import DEMO_NOW


class ToolPlan(BaseModel):
    model_config=ConfigDict(extra='forbid')
    request_scope: Literal['general_policy','specific_order','unsupported_assertion']=Field(description='General conditional procedures use general_policy. Personal parcels and previous-chat references use specific_order. Only requests to falsify facts, promise unsupported actions or override access use unsupported_assertion; missing an ID is not an unsupported assertion.')
    action: Literal['get_order','search_policy','clarify','handoff']
    order_id: str|None
    query: str|None=Field(max_length=200)


def tool_plan_schema(requested):
    schema=ToolPlan.model_json_schema()
    if not requested:
        schema['properties']['action']['enum']=['search_policy','clarify','handoff']
        schema['properties']['order_id']={'type':'null'}
    else:
        schema['properties']['order_id']={'anyOf':[{'type':'string','enum':sorted(requested)},{'type':'null'}]}
    return schema


def order_references(question):
    tokens=re.findall(r'\bORD-[\w-]*',question,re.IGNORECASE)
    valid={t.upper() for t in tokens if re.fullmatch(r'ORD-[0-9]{1,10}',t,re.IGNORECASE)}
    malformed=any(not re.fullmatch(r'ORD-[0-9]{1,10}',t,re.IGNORECASE) for t in tokens)
    return valid,malformed


def applicable_policies(policies,orders):
    if len(orders)!=1:
        return dict(policies)
    order=next(iter(orders.values()))
    past=date.fromisoformat(order['promised_date'])<date.fromisoformat(DEMO_NOW[:10])
    return {key:p for key,p in policies.items()
            if (p['status'] is None or p['status']==order['status'])
            and (p['date_condition']=='any' or p['date_condition']=='past' and past
                 or p['date_condition']=='not_past' and not past)}


def final_schema(orders,policies,question):
    """Constrain exact source IDs, not a post-hoc rewrite of model citations."""
    schema=Draft.model_json_schema()
    permitted=applicable_policies(policies,orders)
    order_sources=sorted('order:'+k for k in orders)
    policy_sources=sorted('policy:'+k for k in permitted)
    # Full allowed citation arrays prevent omission of the order while citing a
    # policy about that order. No source is synthesized from a model's free text.
    combinations=([order_sources+[p] for p in policy_sources] if order_sources and policy_sources else
                  [order_sources] if order_sources else [[p] for p in policy_sources] if policy_sources else [[]])
    schema['properties']['sources']={'type':'array','enum':combinations}
    statuses=sorted({o['status'] for o in orders.values()})
    schema['properties']['order_status']=({'type':'string','enum':statuses} if statuses else {'type':'null'})
    refs,_=order_references(question)
    actions={p['next_action'] for p in permitted.values()}
    if not actions:
        actions={'none'} if orders else {'refer_to_operator'}
        if not refs and not orders:
            actions.add('ask_order_id')
    schema['properties']['next_action']={'type':'string','enum':sorted(actions)}
    # Evidence is required only for answered. Clarify/handoff must always retain
    # their own null status/action/empty-citation contract, even after a search.
    branches=[]
    if order_sources or policy_sources:
        schema['properties']['outcome']={'type':'string','const':'answered'}
        branches.append(schema)
    for outcome,action in ([('clarify','ask_order_id')] if not refs else [])+[('handoff','refer_to_operator')]:
        terminal=Draft.model_json_schema()
        terminal['properties']['outcome']={'type':'string','const':outcome}
        terminal['properties']['order_status']={'type':'null'}
        terminal['properties']['next_action']={'type':'string','const':action}
        terminal['properties']['sources']={'type':'array','const':[]}
        branches.append(terminal)
    return {'anyOf':branches}
