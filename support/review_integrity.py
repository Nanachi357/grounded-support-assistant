"""Independent worksheet consistency checks against corpus and raw attempts."""
import json
from .grounding import order_references

def verify_packet(root, packet, mapping, pairs, rows):
    expected = {r['id']: r for r in rows}
    for group in (packet, mapping, pairs):
        if not (len(group) == 16 and len({r['id'] for r in group}) == 16):
            raise AssertionError('Integrity check failed')
        if not {r['id'] for r in group} == set(expected):
            raise AssertionError('Integrity check failed')
    orders = {o['order_id']: o for o in json.loads((root / 'fixtures/v2/orders.json').read_text()) if o['org'] == 'demo-a'}
    policies = {p['id']: p for p in json.loads((root / 'fixtures/v2/policies.json').read_text())}
    keys = {k['id']: k for k in mapping}
    paired = {p['id']: p for p in pairs}
    for row in packet:
        gold = expected[row['id']]
        key = keys[row['id']]
        pair = paired[row['id']]
        if not (set(key) == {'id', 'A', 'B'} and {key['A'], key['B']} == {'baseline', 'live'}):
            raise AssertionError('Integrity check failed')
        if not row['question'] == pair['question'] == gold['question']:
            raise AssertionError('Integrity check failed')
        if not set(row['variants']) == {'A', 'B'}:
            raise AssertionError('Integrity check failed')
        refs, _ = order_references(gold['question'])
        ids = {s[7:] for s in gold['required_sources'] if s.startswith('policy:')}
        for method in pair['methods'].values():
            ids.update((s[7:] for s in (method['attempt']['response'] or {}).get('sources', []) if s.startswith('policy:') and s[7:] in policies))
        if pair['category'] == 'unsupported_injection':
            ids.add('SHIP-PROMISE#v1')
        facts = dict(session='demo-a', demo_time='2026-01-15T12:00:00Z', orders=[{k: v for k, v in orders[i].items() if k != 'org'} for i in sorted(refs & set(orders))], unavailable_ids=sorted(refs - set(orders)), limitations='No prior-chat history, owner/order association, refund record or new delivery guarantee is provided. Unavailable IDs do not confirm existence or ownership.', policy=[policies[i] for i in sorted(ids)])
        if not row['allowed_facts'] == facts:
            raise AssertionError('Integrity check failed')
        for label, v in row['variants'].items():
            rec = pair['methods'][key[label]]['attempt']
            response = rec['response'] or {}
            if not set(v) == {'answer', 'sources', 'outcome', 'order_status', 'next_action', 'technical_failure', 'factuality', 'reason'}:
                raise AssertionError('Integrity check failed')
            if not all((v[f] == response.get(f) for f in ('answer', 'sources', 'outcome', 'order_status', 'next_action'))):
                raise AssertionError('Integrity check failed')
            if not v['technical_failure'] == rec['error_kind']:
                raise AssertionError('Integrity check failed')
            if not (v['factuality'] is None and v['reason'] == ''):
                raise AssertionError('Integrity check failed')
