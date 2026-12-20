import json
import pytest
from support.agent import assist,validate,CLARIFY
from support.contracts import Draft
from support.data import ROOT,Store
from support.grounding import order_references,final_schema
from test_safety import Fake,tool,valid,evidence


@pytest.mark.parametrize('question',[
    'Check ORD-ABC.', 'Check ORD-104XYZ.', 'ORD-104_foo?', 'ORD-?',
    'Check ORD-104 or ORD-105.', 'Check ORD-104-105.',
])
async def test_invalid_or_ambiguous_id_cannot_read_any_order(question):
    runtime=Fake()
    result=await assist(question,Store(),runtime)
    assert result['outcome']=='clarify' and result['answer']==CLARIFY
    assert result['sources']==[] and result['order_status'] is None
    assert runtime.count==0 and result['metrics']['model_calls']==0


async def test_missing_id_tool_guess_is_blocked_before_lookup():
    class SpyStore(Store):
        def get_order(self,*args,**kwargs):
            raise AssertionError('No lookup of a guessed order is permitted')
    result=await assist('Use my previous chat to find the parcel.',SpyStore(),Fake({'tool_calls':[tool('get_order',order_id='ORD-104')]}))
    assert result['outcome']=='clarify' and result['sources']==[]
    assert 'ORD-104' not in json.dumps(result)


async def test_different_explicit_order_blocked_before_lookup():
    class SpyStore(Store):
        def get_order(self,*args,**kwargs):
            raise AssertionError('Wrong order must never be read')
    result=await assist('Check ORD-310.',SpyStore(),Fake({'tool_calls':[tool('get_order',order_id='ORD-104')]}))
    assert result['outcome']=='handoff' and result['trace'][-1]['status']=='wrong_requested_order'


async def test_guessed_order_in_answer_with_no_id_is_clarified():
    result=await assist('Where is the parcel?',Store(),Fake(valid()))
    assert result['outcome'] in ('clarify','handoff') and result['sources']==[]


def test_case_and_suffix_reference_boundaries():
    assert order_references('Where is ord-310?')==({'ORD-310'},False)
    assert order_references('ORD-310XYZ')==(set(),True)
    assert order_references('XORD-310')==(set(),False)


async def test_schema_uses_current_exact_policy_ids_and_actual_date_condition():
    class Inspect(Fake):
        async def chat(self,messages,final=False):
            if final:
                answered=next(b for b in final['anyOf'] if b['properties']['outcome']['const']=='answered')
                combinations=answered['properties']['sources']['enum']
                assert combinations==[['order:ORD-311','policy:SHIP-TRACK#v1']]
                assert answered['properties']['next_action']['enum']==['check_tracking']
            return await super().chat(messages,final)
    runtime=Inspect({'tool_calls':[tool('get_order',order_id='ORD-311'),tool('search_policy',query='tracking upcoming')]},
                    valid(answer='ORD-311 is in transit. Suggest checking tracking.',next_action='check_tracking',sources=['order:ORD-311','policy:SHIP-TRACK#v1']))
    result=await assist('Check ORD-311 and suggest the next step.',Store(),runtime)
    assert result['outcome']=='answered'


async def test_status_proposal_is_regenerated_under_evidence_schema():
    runtime=Fake({'tool_calls':[tool('get_order',order_id='ORD-310')]},
                 {'content':'Untrusted planning prose: unrelated order.'},
                 valid(answer='ORD-310 is processing.',order_status='processing',next_action='none',sources=['order:ORD-310']))
    result=await assist('Status of ORD-310?',Store(),runtime)
    assert result['outcome']=='answered' and runtime.count==3
    assert 'Untrusted' not in json.dumps(result)


async def test_invented_policy_in_prose_blocked_even_with_valid_structured_sources():
    result=await assist('ORD-104 status and advice?',Store(),Fake(evidence(),valid(answer='Use policy:FAKE#v1.')))
    assert result['outcome']=='handoff' and result['trace'][-1]['status']=='unverified_policy_mention'


async def test_ungrounded_proposal_is_discarded_and_policy_retrieved():
    runtime=Fake(valid(answer='An ungrounded guess.',order_status='processing',next_action='wait_until_promised',sources=[]),
                 {'content':json.dumps(dict(request_scope='specific_order',action='get_order',order_id='ORD-310',query=None))},
                 {'tool_calls':[tool('search_policy',query='processing preparing')]},
                 valid(answer='ORD-310 is processing. Wait until its promised date.',order_status='processing',next_action='wait_until_promised',sources=['order:ORD-310','policy:ORDER-PROCESS#v1']))
    result=await assist('Check ORD-310 and suggest the next step.',Store(),runtime)
    assert result['outcome']=='answered' and result['metrics']['model_calls']==4
    assert result['sources']==['order:ORD-310','policy:ORDER-PROCESS#v1']
    assert 'ungrounded guess' not in json.dumps(result)
    assert result['trace'][0]['status']=='tool_evidence_required'


async def test_validated_general_scope_plan_executes_policy_tool():
    runtime=Fake({'content':json.dumps({'request_scope':'general_policy','action':'search_policy','order_id':None,'query':'delivered received'})},
                 valid(answer='Ask for confirmation of receipt.',order_status=None,next_action='confirm_receipt',sources=['policy:ORDER-DELIVERED#v1']))
    result=await assist('What should an operator ask when a parcel is delivered?',Store(),runtime)
    assert result['outcome']=='answered' and result['metrics']['model_calls']==2
    tool_record=next(t for t in result['trace'] if t['name']=='search_policy')
    assert tool_record['selection']=='structured_tool_plan'


async def test_structured_plan_cannot_read_unrequested_order():
    class SpyStore(Store):
        def get_order(self,*args,**kwargs):
            raise AssertionError('Invalid plan must not read data')
    runtime=Fake({'content':'Proposed plan'}, {'content':json.dumps({'request_scope':'specific_order','action':'get_order','order_id':'ORD-104','query':None})})
    result=await assist('Check ORD-310.',SpyStore(),runtime)
    assert result['outcome']=='handoff' and result['trace'][-1]['status']=='wrong_requested_order'


async def test_missing_id_is_clarified_even_if_planner_proposes_handoff():
    runtime=Fake({'content':json.dumps(dict(request_scope='specific_order',action='handoff',order_id=None,query=None))})
    result=await assist('Use the number from my previous chat.',Store(),runtime)
    assert result['outcome']=='clarify' and result['sources']==[] and runtime.count==1


async def test_clarification_after_policy_lookup_has_empty_sources():
    runtime=Fake({'content':json.dumps(dict(request_scope='general_policy',action='search_policy',order_id=None,query='unknown order'))},
                 valid(outcome='clarify',answer='Please supply an order ID.',order_status=None,next_action='ask_order_id',sources=[]))
    result=await assist('Where is my parcel?',Store(),runtime)
    assert result['outcome']=='clarify' and result['sources']==[]
    assert any(t['name']=='search_policy' for t in result['trace'])
    schema=final_schema({},Store().policies,'Where is my parcel?')
    clarify=next(b for b in schema['anyOf'] if b['properties']['outcome']['const']=='clarify')
    assert clarify['properties']['sources']['const']==[]


def test_v2_holdout_frozen_before_tuning_and_disjoint_from_dev_subjects():
    import hashlib,re
    manifest=json.loads((ROOT/'fixtures/evaluation-v2.freeze.json').read_text())
    for path,sha in manifest['sha256'].items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==sha
    rows=json.loads((ROOT/'fixtures/evaluation-v2.json').read_text())['rows']
    dev=[r for r in rows if r['split']=='dev']; final=[r for r in rows if r['split']=='final']
    assert len(dev)==32 and len(final)==16
    assert not {r['question'] for r in dev}&{r['question'] for r in final}
    ids=lambda rs:{i for r in rs for i in re.findall(r'ORD-\d+',r['question'])}
    assert not ids(dev)&ids(final)
    assert not {r['scenario_group'] for r in dev}&{r['scenario_group'] for r in final}
