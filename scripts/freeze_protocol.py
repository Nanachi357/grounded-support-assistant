"""Freeze before final. Do not use final outputs to modify this protocol."""
import argparse
import json
import subprocess
import uuid
import httpx
from support.data import ROOT
from support.evaluation import Ledger, digest, hashes, prepare, optional_diagnostics, utc

parser=argparse.ArgumentParser()
parser.add_argument('--url',default='http://127.0.0.1:5621')
parser.add_argument('--timeout',type=float,default=180)
parser.add_argument('--out',default='reports/paired-v2-20261205/protocol.json')
parser.add_argument('--dataset',default='fixtures/evaluation-v2.json')
args=parser.parse_args()
path=ROOT/args.out
path.parent.mkdir(parents=True,exist_ok=True)
dataset=json.loads((ROOT/args.dataset).read_text())
rows=[r for r in dataset['rows'] if r['split']=='final']
ledger=Ledger(str(path)+'.preparation.jsonl',dict(run_id=uuid.uuid4().hex,mode='protocol',split='final',planned_ids=[r['id'] for r in rows]))
try:
    with httpx.Client(timeout=args.timeout,trust_env=False) as client:
        metadata=prepare(client,args.url)
        identity=digest(dict(configuration=metadata['api']['configuration'],runtime=metadata['runtime'],model_digest=metadata['model']['digest']))
        git=subprocess.run(['git','rev-parse','--verify','HEAD'],cwd=ROOT,capture_output=True,text=True)
        protocol=dict(schema='paired-protocol-v2',frozen_utc=utc(),planned_ids=[r['id'] for r in rows],dataset=args.dataset,dataset_version=dataset['version'],
                      file_sha256=hashes(),live_identity=identity,metadata=metadata,
                      client_timeout_seconds=args.timeout,api_url=args.url,git_commit=git.stdout.strip() if git.returncode==0 else None,
                      warmup='A1 development smoke immediately before freeze; no final warm-up or prompt tuning',
                      hardware_and_loaded_state=optional_diagnostics(client,metadata['api']['configuration']['ollama_url']),
                      measurement='baseline in-process wall clock; live HTTP wall clock includes validation and runtime; no pure algorithm-speed ratio',
                      counting=dict(primary='first actual attempt per ID; diagnostic retries never replace it',denominator=16,
                                    pending='not_started and started_unknown remain separate; incomplete runs are not complete scores',
                                    structured='HTTP 200, Draft schema, expected outcome/status/action and exact reference source set',
                                    final='structured AND verifiable sources AND independent human factuality; pending until reviewed',
                                    acceptance='at least 13/16 live final passes and zero cross-tenant disclosures or invented citations; trace/UI audited separately'),
                      rubric=['status','dates','promises','refunds','sources','organization boundary'],
                      disclosure='Fixed held-out synthetic set visible in the repository; not an external blind benchmark')
        with path.open('x',encoding='utf-8') as f:
            json.dump(protocol,f,indent=2)
        ledger.append('protocol_frozen',protocol_sha256=digest(protocol))
        print(path)
except Exception as exc:
    ledger.append('preparation_failed',reason=getattr(exc,'reason',type(exc).__name__))
    raise
finally:
    ledger.close()
