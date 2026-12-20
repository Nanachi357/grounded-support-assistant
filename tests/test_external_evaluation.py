import json,os,subprocess,sys
from pathlib import Path

def test_external_baseline_then_retained_integrity(tmp_path):
    root=Path(__file__).resolve().parents[1]
    report=tmp_path/'baseline.jsonl'
    env=dict(os.environ,PYTHONPATH=str(root))
    p=subprocess.run([sys.executable,'scripts/evaluate.py','--mode','baseline','--split','final','--dataset','fixtures/evaluation-v2.json','--protocol','reports/paired-v2-20261205/protocol.json','--report',str(report)],cwd=root,env=env,capture_output=True)
    assert p.returncode==0,p.stderr
    assert json.loads(p.stdout.splitlines()[-1])['structured_passes']==11
    p=subprocess.run([sys.executable,'scripts/verify_v2_results.py','--check'],cwd=root,env=env,capture_output=True)
    assert p.returncode==0,p.stderr
