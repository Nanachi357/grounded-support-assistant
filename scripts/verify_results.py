"""Verify report derivation without invoking the model or modifying primary evidence."""
import hashlib
import json
import statistics
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from support.data import ROOT
from support.evaluation import checks, hashes, read_events, summary

dest=ROOT/'reports/paired-20261205'
protocol=json.loads((dest/'protocol.json').read_text())
paired=json.loads((dest/'paired-summary.json').read_text())
rows={r['id']:r for r in json.loads((ROOT/'fixtures/evaluation.json').read_text())['rows'] if r['split']=='final'}
assert list(rows)==protocol['planned_ids'] and len(rows)==16
assert hashes()==protocol['file_sha256']
assert protocol['file_sha256']['fixtures/evaluation.json']=='912c5041a91f91343c8f2797eabdaed7985794fd2c3f1e99b12785328a6d1f9b'
assert [c['denominator'] for c in paired['classes']]==[2,3,2,3,3,3]
for mode in ('baseline','live'):
    path=dest/f'{mode}-final.jsonl'
    events=read_events(path)
    header=events[0]
    state=summary(events)
    assert header['mode']==mode and header['split']=='final'
    assert header['planned_ids']==list(rows)
    assert header['file_sha256']==protocol['file_sha256']
    assert state['status']=='complete' and state['completed']==16
    assert not state['diagnostic_attempts']
    assert len([e for e in events if e['kind']=='attempt_started'])==16
    assert len([e for e in events if e['kind']=='attempt_finished'])==16
    assert events[-1]['identity_unchanged']
    assert paired['raw_sha256'][path.name]==hashlib.sha256(path.read_bytes()).hexdigest()
    for pair in paired['pairs']:
        record=state['first_attempts'][pair['id']]
        assert pair['methods'][mode]['attempt']==record
        assert checks(rows[pair['id']],record['response'],record['http_status'])==record['checks']
    assert paired['totals'][mode]==state['structured_passes']
    assert abs(paired['measurements'][mode]['observer_median_seconds']-statistics.median(r['elapsed_seconds'] for r in state['first_attempts'].values()))<1e-9
    if mode=='live':
        assert len(state['identity_checks'])==1 and state['identity_checks'][0]['verified']
repeats=read_events(dest/'live-diagnostic-repeats.jsonl')
assert repeats[0]['parent_sha256']==hashlib.sha256((dest/'live-final.jsonl').read_bytes()).hexdigest()
assert repeats[-1]['primary_unchanged'] and repeats[-1]['configuration_unchanged']
first=summary(read_events(dest/'live-final.jsonl'))['first_attempts']
repeat_finishes=[e for e in repeats if e['kind']=='attempt_finished']
assert len(repeat_finishes)==8
assert all(e['attempt_number']==2 and e['primary_attempt_id']==first[e['id']]['attempt_id'] for e in repeat_finishes)
assert all(not e['structured_pass'] for e in repeat_finishes)
reviews=json.loads((dest/'independent-review.json').read_text())
key=json.loads((dest/'review-key.json').read_text())
assert {r['id'] for r in reviews}==set(rows) and len(reviews)==16
assert Counter(k['A'] for k in key)=={'baseline':8,'live':8}
for review in reviews:
    mapping=next(k for k in key if k['id']==review['id'])
    pair=next(p for p in paired['pairs'] if p['id']==review['id'])
    assert review['allowed_facts']['session']=='demo-a'
    assert all(o['order_id'] in {'ORD-104','ORD-105','ORD-106'} for o in review['allowed_facts']['orders'])
    for label, variant in review['variants'].items():
        response=pair['methods'][mapping[label]]['attempt']['response']
        assert variant['answer']==response['answer'] and variant['sources']==response['sources']
        assert variant['factuality'] is None and variant['reason']==''
old=json.loads((dest/'historical-evidence-sha256.json').read_text())
assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==sha for p,sha in old.items())
for doc in ('results.md','demo.md'):
    import re
    for target in re.findall(r'\]\(([^)]+)\)',(ROOT/'docs'/doc).read_text()):
        if not target.startswith(('http://','https://')):
            assert ((ROOT/'docs')/target.split('#')[0]).exists(), target
proof=dict(verified_utc=datetime.now(timezone.utc).isoformat(),status='passed',
           checks=['fixed 16-ID order and six class sizes','all first attempts complete and unmodified',
                   'runtime/code/data identity verified before and after','scores and medians derived from primary records',
                   'eight repeats linked and excluded','32 unanswered review slots with balanced A/B mapping',
                   'review variants match raw responses and facts exclude foreign attributes',
                   'historical reports unchanged','results/demo relative links resolve'],
           primary_sha256=paired['raw_sha256'],structured_only=paired['totals'],independent_quality='pending')
(dest/'integrity-check.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof,indent=2))
