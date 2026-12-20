"""Verify both v2 derivation and preservation of historical evidence, without Ollama."""
import hashlib
import sys
import json
import statistics
from collections import Counter
from datetime import datetime, timezone
from support.data import ROOT
from support.evaluation import hashes, read_events, summary, checks

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
IS_PUBLIC = (ROOT / 'PUBLIC-EXPORT.json').exists()
if IS_PUBLIC:
    from support.public_inventory import verify_inventory
    verify_inventory(ROOT, json.loads((ROOT / 'PUBLIC-EXPORT.json').read_text(encoding='utf-8')))
dest = ROOT / 'reports/paired-v2-20261205'
proto = json.loads((dest / 'protocol.json').read_text())
paired = json.loads((dest / 'paired-summary.json').read_text())
dataset = json.loads((ROOT / proto['dataset']).read_text())
rows = {r['id']: r for r in dataset['rows'] if r['split'] == 'final'}
if not (len(rows) == 16 and list(rows) == proto['planned_ids']):
    raise AssertionError('Integrity check failed')
if not hashes() == proto['file_sha256']:
    raise AssertionError('Integrity check failed')
if not [c['denominator'] for c in paired['classes']] == [2, 3, 2, 3, 3, 3]:
    raise AssertionError('Integrity check failed')
author = json.loads((ROOT / 'fixtures/evaluation-v2.freeze.json').read_text())
if not all((sha(ROOT / p) == value for p, value in author['sha256'].items())):
    raise AssertionError('Integrity check failed')
preserve = json.loads((ROOT / 'reports/v2-preservation.json').read_text())
if not IS_PUBLIC:
    if not all((sha(ROOT / p) == value for p, value in preserve['previous_evidence_sha256'].items())):
        raise AssertionError('Integrity check failed')
v1 = json.loads((ROOT / 'reports/paired-20261205/protocol.json').read_text())
if not IS_PUBLIC:
    if not all((sha(ROOT / 'archives/v1-20261205' / p) == value for p, value in v1['file_sha256'].items())):
        raise AssertionError('Integrity check failed')
for mode in ('baseline', 'live'):
    path = dest / f'{mode}-final.jsonl'
    events = read_events(path)
    s = summary(events)
    if not (s['status'] == 'complete' and s['completed'] == 16):
        raise AssertionError('Integrity check failed')
    if not (events[0]['planned_ids'] == list(rows) and events[0]['file_sha256'] == proto['file_sha256']):
        raise AssertionError('Integrity check failed')
    if not (events[-1]['identity_unchanged'] and (not s['diagnostic_attempts'])):
        raise AssertionError('Integrity check failed')
    if not len([e for e in events if e['kind'] == 'attempt_started']) == 16:
        raise AssertionError('Integrity check failed')
    if not len([e for e in events if e['kind'] == 'attempt_finished']) == 16:
        raise AssertionError('Integrity check failed')
    if not sha(path) == paired['raw_sha256'][mode]:
        raise AssertionError('Integrity check failed')
    for p in paired['pairs']:
        r = s['first_attempts'][p['id']]
        if not r == p['methods'][mode]['attempt']:
            raise AssertionError('Integrity check failed')
        if not r['checks'] == checks(rows[p['id']], r['response'] or {}, r['http_status']):
            raise AssertionError('Integrity check failed')
    if not s['structured_passes'] == paired['totals'][mode]:
        raise AssertionError('Integrity check failed')
    if not abs(statistics.median((r['elapsed_seconds'] for r in s['first_attempts'].values())) - paired['measurements'][mode]['median_seconds']) < 1e-09:
        raise AssertionError('Integrity check failed')
    if mode == 'live':
        if not (s['identity_checks'] and all((e['verified'] for e in s['identity_checks']))):
            raise AssertionError('Integrity check failed')
packet = json.loads((dest / 'independent-review.json').read_text())
mapping = json.loads((dest / 'review-key.json').read_text())
from support.review_integrity import verify_packet
verify_packet(ROOT, packet, mapping, paired['pairs'], list(rows.values()))
if (dest / 'live-repeats.jsonl').exists():
    events = read_events(dest / 'live-repeats.jsonl')
    if not (events[0]['parent_sha256'] == sha(dest / 'live-final.jsonl') and events[-1]['primary_unchanged']):
        raise AssertionError('Integrity check failed')
proof = dict(verified_utc=datetime.now(timezone.utc).isoformat(), status='passed', old_evidence_files_preserved=len(preserve['previous_evidence_sha256']) if not IS_PUBLIC else 'see PUBLIC-EXPORT.json historical coverage', v1_source_snapshot_matches=True if not IS_PUBLIC else 'private original only', pre_tuning_dataset_unchanged=True, configuration_unchanged=True, first_attempts_complete_and_unchanged=True, structured_only=paired['totals'], independent_quality='pending; 32 blank judgments', raw_sha256=paired['raw_sha256'])
if '--check' not in sys.argv:
    (dest / 'integrity-check.json').write_text(json.dumps(proof, indent=2), encoding='utf-8')
print(json.dumps(proof, indent=2))
