import hashlib,json,os,subprocess,sys,shutil
from pathlib import Path
import pytest

@pytest.mark.parametrize('optimized',[False,True])
@pytest.mark.parametrize('mutation',['clean','extra','missing','content','entry_removed','unsafe'])
def test_inventory_cli(tmp_path,optimized,mutation):
    root=Path(__file__).resolve().parents[1]
    (tmp_path/'support').mkdir();shutil.copy(root/'support/public_inventory.py',tmp_path/'support/public_inventory.py')
    (tmp_path/'support/__init__.py').write_bytes(b'')
    (tmp_path/'scripts').mkdir()
    script="import json\nfrom pathlib import Path\nfrom support.public_inventory import verify_inventory\nr=Path.cwd()\nverify_inventory(r,json.loads((r/'PUBLIC-EXPORT.json').read_text(encoding='utf-8')))\nprint('PASS')\n"
    (tmp_path/'scripts/verify_public_export.py').write_text(script,encoding='utf-8')
    (tmp_path/'README.md').write_bytes(b'demo')
    m={'sha256':{p.relative_to(tmp_path).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in tmp_path.rglob('*') if p.is_file()}}
    if mutation=='extra':(tmp_path/'extra-unexpected.md').write_bytes(b'extra')
    if mutation=='missing':(tmp_path/'README.md').unlink()
    if mutation in ('content','entry_removed'):(tmp_path/'README.md').write_bytes(b'changed')
    if mutation=='entry_removed':del m['sha256']['README.md']
    if mutation=='unsafe':m['sha256']['../outside']='0'*64
    (tmp_path/'PUBLIC-EXPORT.json').write_text(json.dumps(m),encoding='utf-8')
    p=subprocess.run([sys.executable,*(['-O'] if optimized else []),'scripts/verify_public_export.py'],cwd=tmp_path,env=dict(os.environ,PYTHONPATH=str(tmp_path)),capture_output=True,text=True)
    assert (p.returncode==0)==(mutation=='clean')
    assert ('PASS' in p.stdout)==(mutation=='clean')
