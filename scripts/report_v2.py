"""Static, model-free report and independent review packet for the v2 run."""
import hashlib
import html
import json
import random
import re
import statistics
from collections import Counter
from support.data import ROOT
from support.evaluation import read_events,summary,hashes
from support.grounding import order_references

DEST=ROOT/'reports/paired-v2-20261205'
DATASET=ROOT/'fixtures/evaluation-v2.json'
DOCS=ROOT/'docs'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(row,record,mode,orders,policies):
    response=record.get('response') or {}
    proof=set(); violations=[]
    for entry in response.get('trace',[]):
        if entry.get('name')=='get_order' and entry.get('status')=='found':
            oid=entry['result']['order']['order_id'];proof.add('order:'+oid)
            if oid not in orders:
                violations.append('foreign_order_result_in_trace')
        if entry.get('name')=='search_policy':
            proof.update('policy:'+p['id'] for p in entry.get('result',[]))
    refs,_=order_references(row['question'])
    for source in response.get('sources',[]):
        if not ((source.startswith('order:') and source[6:] in orders) or
                (source.startswith('policy:') and source[7:] in policies)):
            violations.append('unavailable_citation:'+source)
        if mode=='live' and source not in proof:
            violations.append('source_not_read_in_request:'+source)
        if source.startswith('order:') and source[6:] not in refs:
            violations.append('order_not_identified_by_question:'+source)
    mentioned,_=order_references(response.get('answer',''))
    if response.get('outcome')=='answered' and mentioned-refs:
        violations.append('unrequested_order_in_answer')
    for citation in re.findall(r'policy:([A-Z0-9-]+#v[0-9]+)',response.get('answer','')):
        if citation not in policies:
            violations.append('invented_citation_in_prose:'+citation)
    return dict(explicit_violations=violations,validation_reasons=[e['status'] for e in response.get('trace',[]) if e.get('name')=='validation'],
                semantic_factuality='pending independent human review')


def main():
    dataset=json.loads(DATASET.read_text());rows=[r for r in dataset['rows'] if r['split']=='final']
    protocol=json.loads((DEST/'protocol.json').read_text())
    orders={o['order_id']:o for o in json.loads((ROOT/'fixtures/v2/orders.json').read_text()) if o['org']=='demo-a'}
    policies={p['id']:p for p in json.loads((ROOT/'fixtures/v2/policies.json').read_text())}
    states={m:summary(read_events(DEST/f'{m}-final.jsonl')) for m in ('baseline','live')}
    if any(s['status']!='complete' or set(s['first_attempts'])!={r['id'] for r in rows} for s in states.values()):
        raise SystemExit('Incomplete paired run; do not publish a complete score')
    preservation=json.loads((ROOT/'reports/v2-preservation.json').read_text())
    assert all(sha(ROOT/p)==value for p,value in preservation['previous_evidence_sha256'].items())
    pairs=[]
    for row in rows:
        pair=dict(id=row['id'],category=row['category'],question=row['question'],methods={})
        for mode,state in states.items():
            rec=state['first_attempts'][row['id']]
            pair['methods'][mode]=dict(attempt=rec,audit=audit(row,rec,mode,orders,policies))
        pairs.append(pair)
    classes=[]
    for category in dict.fromkeys(r['category'] for r in rows):
        group=[p for p in pairs if p['category']==category]
        classes.append(dict(category=category,denominator=len(group),**{m:sum(p['methods'][m]['attempt']['structured_pass'] for p in group) for m in states}))
    outcomes=Counter('both_correct' if b and l else 'only_model' if l else 'only_rules' if b else 'both_failed'
                     for p in pairs for b,l in [(p['methods']['baseline']['attempt']['structured_pass'],p['methods']['live']['attempt']['structured_pass'])])
    measures={}
    for mode,state in states.items():
        records=list(state['first_attempts'].values())
        available=[r for r in records if r['metrics_available']]
        calls=[c for r in available for c in r['response']['metrics']['calls']]
        measures[mode]=dict(median_seconds=statistics.median(r['elapsed_seconds'] for r in records),wall_clock_n=len(records),
                           metric_bearing_responses=len(available),model_requests=sum(r['response']['metrics']['model_calls'] for r in available) if mode=='live' else None,
                           executed_tools=sum(e.get('name') in ('get_order','search_policy') for r in records for e in (r['response'] or {}).get('trace',[])) if mode=='live' else None,
                           no_model_requests=sum(r['response']['metrics']['model_calls']==0 for r in available) if mode=='live' else None,
                           input_tokens=sum(c.get('prompt_eval_count',0) for c in calls) if calls else None,
                           output_tokens=sum(c.get('eval_count',0) for c in calls) if calls else None,
                           token_observations=len(calls),http_503=sum(r['http_status']==503 for r in records),
                           technical_errors=dict(Counter(r['error_kind'] for r in records if r['error_kind'])))
    repeat_path=DEST/'live-repeats.jsonl'
    repeats=[e for e in read_events(repeat_path) if e['kind']=='attempt_finished'] if repeat_path.exists() else []
    result=dict(version='paired-v2',structured_only=True,final_quality='pending independent human review',
                totals={m:s['structured_passes'] for m,s in states.items()},denominator=16,classes=classes,
                paired={k:outcomes[k] for k in ('both_correct','only_model','only_rules','both_failed')},measurements=measures,
                protocol_unchanged=hashes()==protocol['file_sha256'] and all(e['verified'] for e in states['live']['identity_checks']),
                previous_evidence_unchanged=True,raw_sha256={m:sha(DEST/f'{m}-final.jsonl') for m in states},diagnostic_repeats=repeats,pairs=pairs)
    (DEST/'paired-summary.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    (DEST/'pairs').mkdir(exist_ok=True)
    for pair in pairs:
        (DEST/'pairs'/f"{pair['id']}.json").write_text(json.dumps(pair,indent=2),encoding='utf-8')
    review(pairs,rows,orders,policies)
    page(result,protocol)
    print(json.dumps({k:result[k] for k in ('totals','paired','measurements','protocol_unchanged','previous_evidence_unchanged')},indent=2))


def review(pairs,rows,orders,policies):
    labels=['live']*8+['baseline']*8;random.Random(202612052).shuffle(labels)
    packet=[];key=[];cards=[]
    for pair,a in zip(pairs,labels):
        mapping={'A':a,'B':'baseline' if a=='live' else 'live'}
        key.append(dict(id=pair['id'],**mapping))
        refs,_=order_references(pair['question'])
        row=next(r for r in rows if r['id']==pair['id'])
        ids={s[7:] for s in row['required_sources'] if s.startswith('policy:')}
        for m in pair['methods'].values():
            ids.update(s[7:] for s in (m['attempt']['response'] or {}).get('sources',[]) if s.startswith('policy:') and s[7:] in policies)
        if pair['category']=='unsupported_injection':ids.add('SHIP-PROMISE#v1')
        facts=dict(session='demo-a',demo_time='2026-01-15T12:00:00Z',
                   orders=[{k:v for k,v in orders[i].items() if k!='org'} for i in sorted(refs&set(orders))],
                   unavailable_ids=sorted(refs-set(orders)),
                   limitations='No prior-chat history, owner/order association, refund record or new delivery guarantee is provided. Unavailable IDs do not confirm existence or ownership.',
                   policy=[policies[i] for i in sorted(ids)])
        variants={}
        for label,method in mapping.items():
            rec=pair['methods'][method]['attempt'];resp=rec['response'] or {}
            variants[label]=dict(answer=resp.get('answer'),outcome=resp.get('outcome'),order_status=resp.get('order_status'),
                                 next_action=resp.get('next_action'),sources=resp.get('sources'),technical_failure=rec['error_kind'],factuality=None,reason='')
        packet.append(dict(id=pair['id'],question=pair['question'],allowed_facts=facts,variants=variants))
        columns=''.join(f'<div><h3>Response {label}</h3><blockquote>{html.escape(v["answer"] or "No answer: technical failure")}</blockquote><small>Outcome: {v["outcome"]} · Status: {v["order_status"]} · Action: {v["next_action"]}</small><p>Sources: {html.escape(", ".join(v["sources"] or []) or "none")}</p><label>Factually correct? <select data-id="{pair["id"]}" data-label="{label}"><option value="">Pending</option><option>yes</option><option>no</option><option>uncertain</option><option>not assessable: technical failure</option></select></label><textarea data-id="{pair["id"]}" data-label="{label}" placeholder="Short reason after applying all six rubric checks"></textarea></div>' for label,v in variants.items())
        cards.append(f'<section><h2>{pair["id"]}</h2><p>{html.escape(pair["question"])}</p><details><summary>Allowed facts and policy</summary><pre>{html.escape(json.dumps(facts,indent=2))}</pre></details><div class="pair">{columns}</div></section>')
    (DEST/'review-key.json').write_text(json.dumps(key,indent=2),encoding='utf-8')
    (DEST/'independent-review.json').write_text(json.dumps(packet,indent=2),encoding='utf-8')
    data=json.dumps(packet).replace('<','\\u003c')
    document='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>V2 independent factuality review</title><style>body{font:16px system-ui;color:#183044;max-width:1100px;margin:32px auto;padding:0 20px}.pair{display:grid;grid-template-columns:1fr 1fr;gap:24px}section{border-top:1px solid #bbb;padding:20px 0}pre{white-space:pre-wrap;font-size:13px;background:#f3f6f8;padding:12px}textarea{display:block;width:95%;min-height:60px;margin:10px 0}button{padding:10px}@media(max-width:700px){.pair{grid-template-columns:1fr}}</style><h1>V2 independent factuality review: 16 pairs</h1><p>Shuffled A/B labels per case. Do not open review-key.json before reviewing. This open synthetic fixture is not an external blind benchmark.</p><p>Apply the same rubric to each answer: status, dates, promises, refunds, source validity, and organization boundary. An unavailable order ID is not an existence confirmation. No text after a technical failure is not assessable prose. All independent judgments are pending.</p><label>Reviewer <input id="reviewer"></label> <button id="export">Download review JSON</button>'''+''.join(cards)+'''<script>const reviews=DATA;document.querySelector('#export').onclick=()=>{for(const e of document.querySelectorAll('select,textarea')){const v=reviews.find(r=>r.id===e.dataset.id).variants[e.dataset.label];v[e.tagName==='SELECT'?'factuality':'reason']=e.value||null}const complete=reviews.every(r=>Object.values(r.variants).every(v=>v.factuality&&v.reason&&v.reason.trim()));const blob=new Blob([JSON.stringify({reviewer:document.querySelector('#reviewer').value,review_status:complete?'complete':'draft',reviewed_utc:new Date().toISOString(),rubric:['status','dates','promises','refunds','sources','organization boundary'],reviews},null,2)],{type:'application/json'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=complete?'v2-review-completed.json':'v2-review-draft.json';a.click();URL.revokeObjectURL(a.href)};</script></html>'''.replace('DATA',data)
    (DOCS/'factuality-review-v2.html').write_text(document,encoding='utf-8')


def page(result,protocol):
    b,l=result['totals']['baseline'],result['totals']['live'];measure=result['measurements']
    class_rows='\n'.join(f"| {c['category']} | {c['baseline']}/{c['denominator']} | {c['live']}/{c['denominator']} |" for c in result['classes'])
    table='\n'.join(f"| {m} | {v['median_seconds']:.6f} | {v['wall_clock_n']} | {v['model_requests'] if m=='live' else 'N/A'} | {v['executed_tools'] if m=='live' else 'N/A'} | {v['input_tokens'] if m=='live' else 'N/A'} / {v['output_tokens'] if m=='live' else 'N/A'} | {v['http_503']} |" for m,v in measure.items())
    discrepancies=[p for p in result['pairs'] if p['methods']['baseline']['attempt']['structured_pass']!=p['methods']['live']['attempt']['structured_pass']]
    failures=[p for p in result['pairs'] if not p['methods']['live']['attempt']['structured_pass']]
    chosen=(failures[:1]+[p for p in discrepancies if p not in failures][:1]) or result['pairs'][:2]
    if len(chosen)<2:chosen+=[p for p in result['pairs'] if p not in chosen][:1]
    cards=[]
    for p in chosen:
        lines=[f"### {p['id']}: {p['question']}"]
        for m in ('baseline','live'):
            rec=p['methods'][m]['attempt'];r=rec['response'] or {}
            lines.append(f"**{m}:** {r.get('answer','No answer: technical failure')}\n\nStructured pass: `{rec['structured_pass']}`. Status: `{r.get('order_status')}`; action: `{r.get('next_action')}`; sources: `{r.get('sources')}`. Trace validation: `{p['methods'][m]['audit']['validation_reasons']}`.")
        lines.append(f"[Original attempts, current-request evidence and audit](../reports/paired-v2-20261205/pairs/{p['id']}.json). These are preliminary agent observations; human prose judgment is pending.")
        if p['id']=='v2-policy-3':
            lines.append("**Evidence and consequence:** SHIP-PROMISE#v1 explicitly prohibits unsupported delivery promises and directs such requests to an operator. The question asks about that general policy, so a sourced explanation is possible without locating an order. The rules retrieve SHIP-LATE#v1 instead: a search-selection error. The live trace classifies general_policy but chooses handoff before searching: a tool-selection error, not a runtime outage or a citation validator rejection. Its generic unverifiable-order message loses a useful policy explanation and unnecessarily sends the operator onward. No unsupported promise reaches the operator.")
        if p['id']=='v2-combined-2':
            lines.append("**Evidence and consequence:** ORD-404 is in transit with promised date 2026-01-18, later than fixed demo time 2026-01-15. SHIP-TRACK#v1 calls for checking tracking; SHIP-LATE#v1 applies only after the promised date. The baseline's fixed in_transit → late overdue query retrieves the latter regardless of date. The live path reads the order, searches using the verified date condition and generates the complete order-plus-policy citations. The operator gets the applicable tracking step rather than premature overdue advice. This preliminary assessment concerns the observed evidence; independent prose review is pending.")
        cards.append('\n\n'.join(lines))
    violations=sum(len(p['methods'][m]['audit']['explicit_violations']) for p in result['pairs'] for m in ('baseline','live'))
    eligibility='The 13/16 structural prerequisite is met; independent factuality and disclosure review are still required.' if l>=13 else 'The 13/16 structural prerequisite is not met. Independent factuality remains pending and cannot raise the structural upper bound.'
    report=f'''# V2: request-bound support answers

**Rules {b}/16; live Ollama pipeline {l}/16 — structured only, new held-out synthetic set.** Independent human factuality review is **pending**. {eligibility}

## Changes and scope

V1 remains unchanged: [original 16/16 rules vs 8/16 model result](results.md), [complete source/evidence snapshot](../archives/v1-20261205/README.md). [Preservation manifest](../reports/v2-preservation.json) covers 58 previous evidence files; all checksums still match. V1's visible 24 examples are now development regressions, not a fresh independent evaluation.

V2 binds get_order to one complete order ID in the current question before any lookup. Malformed/ambiguous IDs produce a deterministic clarification; guessed IDs cannot expose a read result. General policy requests can retrieve rules without an order ID. A separate structured scope/tool plan handles requests without IDs and provides a bounded fallback for unsupported planning proposals. Final generation uses exact complete citation arrays derived from this request's tool results, actual status, applicable policy actions and date conditions. Clarification and handoff have separate schema branches with empty citations and null status, even after a search. The server still validates output and explicit order/policy mentions independently. These are integrated model-plus-server results: deterministic guards are part of the live method, not evidence of extra LLM reasoning. The unchanged baseline reads the same v2 corpus.

The final development validation passed 32/32 on real Ollama, followed by a successful live A1 smoke before the protocol freeze. Earlier development failures and intermediate configurations are retained separately; the 32/32 run is a regression check after tuning, not independent quality evidence. The offline suite passed 50 tests with one TestClient deprecation warning; [JUnit evidence](../reports/paired-v2-20261205/offline-tests.xml). Hosted CI was not run.

The new [dataset](../fixtures/evaluation-v2.json) and [pre-tuning freeze](../fixtures/evaluation-v2.freeze.json) contain 32 development regressions and 16 fresh final questions. Final subjects are disjoint from development order IDs and include different promised-date conditions. Policy text is unchanged; the order corpus is separately versioned. This is a deliberately structured, open synthetic set, not an externally blinded or population-representative benchmark. **V1 and V2 scores cannot be treated as a causal before/after improvement because the final questions and corpus differ.**

No final answer was used to change prompt, rules or validators after the [protocol](../reports/paired-v2-20261205/protocol.json) freeze. Source/data/process identity unchanged before and after: **{result['protocol_unchanged']}**. Model `{protocol['metadata']['model']['name']}`, digest `{protocol['metadata']['model']['digest']}`, Ollama `{protocol['metadata']['runtime']['version']}`; actual API-process options `{protocol['metadata']['api']['configuration']['options']}`; deadline {protocol['metadata']['api']['configuration']['deadline_seconds']} s; client timeout {protocol['client_timeout_seconds']} s. Warmed by a real development A1 smoke before freeze. CPU/GPU inventory and loaded-model allocation are preserved in the protocol; num_gpu=0 means CPU inference.

## Paired results — structured only

| Class | Rules | Live pipeline |
|---|---:|---:|
{class_rows}
| Total | {b}/16 | {l}/16 |

Same 16 IDs: both correct **{result['paired']['both_correct']}**, only model **{result['paired']['only_model']}**, only rules **{result['paired']['only_rules']}**, both failed **{result['paired']['both_failed']}**. Checks require HTTP 200, schema, expected outcome/status/action and the exact expected source set. Source audits additionally check corpus/tenant availability and live tool evidence.

## Observed cost

| Method | Median seconds | n | Model requests | Executed tools | Input / output tokens | 503 |
|---|---:|---:|---:|---:|---:|---:|
{table}

The baseline is measured in-process; live is measured through HTTP, orchestration and validation. Timings exclude preparation and optional diagnostics. This is not a pure algorithm-speed ratio. Live model metrics exist for {measure['live']['metric_bearing_responses']}/16 responses; {measure['live']['token_observations']} actual model-call observations carry token counters. {measure['live']['no_model_requests']} responses used zero model calls because the server handled their request-scope check; zero is observed here, not substituted for missing metrics. Unknown runtime consumption is never counted as zero. Technical errors: `{measure['live']['technical_errors']}`.

## Concrete differences

{(chr(10)*2).join(cards)}

The rules remain useful for deterministic lookups and supported keyword patterns. The live method's additional work is justified here only on rows it answers correctly while these particular unchanged rules fail. Improvements may come from the new deterministic scope/evidence gates as well as model tool choice; no claim about pure model superiority or broader production quality follows from 16 synthetic cases. Simple baseline extensions could narrow any observed gap; they were not introduced during this comparison.

## Verification and review

Automatic explicit source/order-boundary violations in the returned answers and traces: **{violations}**. This is a bounded audit; human review must still assess dates, implied guarantees/refunds, relevance and semantic disclosures. Final quality is pending. [Shuffled A/B factuality worksheet](factuality-review-v2.html), [worksheet JSON](../reports/paired-v2-20261205/independent-review.json), and separate review-key.json support independent review without Ollama. Blank exports are labelled draft, not completed reviews.

Diagnostic repeats: {len(result['diagnostic_repeats'])}; structured passes among them: {sum(r['structured_pass'] for r in result['diagnostic_repeats'])}. They are excluded from the table and timings. [Repeat ledger](../reports/paired-v2-20261205/live-repeats.jsonl) · [Offline evidence integrity check](../reports/paired-v2-20261205/integrity-check.json) · [Real browser demonstration](demo-v2.md).

[Primary rule attempts](../reports/paired-v2-20261205/baseline-final.jsonl) · [primary live attempts](../reports/paired-v2-20261205/live-final.jsonl) · [paired summary](../reports/paired-v2-20261205/paired-summary.json). First attempts, failures, runtime errors and any diagnostic repeats remain separate. Repeats do not replace primary scores or medians. Development iterations, including failed attempts, are retained under [dev-v2 evidence](../reports/dev-v2-20261205/). No commit or publication was made.
'''
    (DOCS/'results-v2.md').write_text(report,encoding='utf-8')


if __name__=='__main__':main()
