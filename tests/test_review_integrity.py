import json,os,shutil,subprocess,sys
from pathlib import Path
import pytest

@pytest.mark.parametrize('mutation',['none','missing_B','bogus_status','same_method','duplicate_key','question','facts','outcome','technical','judgment'])
@pytest.mark.parametrize('optimized',[False,True])
def test_review_copy_rejects_corruption(tmp_path,mutation,optimized):
    root=Path(__file__).resolve().parents[1]
    shutil.copytree(root,tmp_path,dirs_exist_ok=True,ignore=shutil.ignore_patterns('.git','.venv','.runtime','__pycache__','.pytest_cache','*.egg-info'))
    dest=tmp_path/'reports/paired-v2-20261205'
    packet=json.loads((dest/'independent-review.json').read_text());keys=json.loads((dest/'review-key.json').read_text())
    row=packet[0]
    if mutation=='missing_B':del row['variants']['B']
    if mutation=='bogus_status':row['variants']['A']['order_status']='bogus'
    if mutation=='same_method':keys[0]['B']=keys[0]['A']
    if mutation=='duplicate_key':keys[1]=keys[0]
    if mutation=='question':row['question']='altered'
    if mutation=='facts':row['allowed_facts']['orders']=[]
    if mutation=='outcome':row['variants']['A']['outcome']='bogus'
    if mutation=='technical':row['variants']['A']['technical_failure']='bogus'
    if mutation=='judgment':row['variants']['A']['factuality']='yes'
    if mutation!='none':
        (dest/'independent-review.json').write_text(json.dumps(packet))
        (dest/'review-key.json').write_text(json.dumps(keys))
    before=(dest/'integrity-check.json').read_bytes()
    p=subprocess.run([sys.executable,*(['-O'] if optimized else []),'scripts/verify_v2_results.py','--check'],cwd=tmp_path,env=dict(os.environ,PYTHONPATH=str(tmp_path)),capture_output=True)
    assert (p.returncode==0)==(mutation=='none'),p.stderr.decode(errors='replace')
    assert before==(dest/'integrity-check.json').read_bytes()
