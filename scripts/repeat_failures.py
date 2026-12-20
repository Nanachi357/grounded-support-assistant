"""Diagnostic repetitions in a new ledger; immutable primary report stays intact."""
import argparse
import hashlib
import json
import time
import uuid
from pathlib import Path
import httpx
from support.data import ROOT
from support.evaluation import Ledger, checks, digest, hashes, prepare, read_events, request_attempt, summary

parser=argparse.ArgumentParser()
parser.add_argument('--primary',required=True)
parser.add_argument('--protocol',required=True)
parser.add_argument('--report',required=True)
parser.add_argument('--dataset',default='fixtures/evaluation-v2.json')
args=parser.parse_args()
primary=Path(args.primary)
original_sha=hashlib.sha256(primary.read_bytes()).hexdigest()
state=summary(read_events(primary))
protocol=json.loads(Path(args.protocol).read_text())
rows=[r for r in json.loads((ROOT/args.dataset).read_text())['rows']
      if r['id'] in state['first_attempts'] and not state['first_attempts'][r['id']]['structured_pass']]
ledger=Ledger(args.report,dict(run_id=uuid.uuid4().hex,mode='live-diagnostic',split='final-diagnostic',
                              planned_ids=[r['id'] for r in rows],parent_run_id=state['run_id'],
                              parent_sha256=original_sha,excluded_from_primary_score=True,
                              script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
try:
    with httpx.Client(timeout=protocol['client_timeout_seconds'],trust_env=False) as client:
        metadata=prepare(client,protocol['api_url'])
        identity=digest(dict(configuration=metadata['api']['configuration'],runtime=metadata['runtime'],model_digest=metadata['model']['digest']))
        if identity!=protocol['live_identity'] or hashes()!=protocol['file_sha256']:
            raise ValueError('Frozen configuration mismatch')
        ledger.append('metadata',identity=identity,**metadata)
        for row in rows:
            first=state['first_attempts'][row['id']]
            attempt_id=uuid.uuid4().hex
            ledger.append('attempt_started',id=row['id'],attempt_id=attempt_id,attempt_number=2,
                          primary_attempt_id=first['attempt_id'],diagnostic=True,question=row['question'],category=row['category'])
            tick=time.perf_counter()
            status,result,error=request_attempt(client,protocol['api_url'],row['question'])
            check=checks(row,result or {},status)
            ledger.append('attempt_finished',id=row['id'],attempt_id=attempt_id,attempt_number=2,
                          primary_attempt_id=first['attempt_id'],diagnostic=True,http_status=status,response=result,
                          response_available=result is not None,metrics_available=isinstance((result or {}).get('metrics'),dict),
                          error_kind=error,checks=check,structured_pass=all(check.values()),
                          elapsed_seconds=round(time.perf_counter()-tick,6),text_factuality_pass=None)
            print(row['id'],all(check.values()),flush=True)
        ledger.append('run_finished',primary_unchanged=original_sha==hashlib.sha256(primary.read_bytes()).hexdigest(),
                      configuration_unchanged=hashes()==protocol['file_sha256'])
except KeyboardInterrupt:
    ledger.append('run_interrupted',reason='keyboard_interrupt')
except Exception as exc:
    ledger.append('run_interrupted',reason=type(exc).__name__)
finally:
    ledger.close()
