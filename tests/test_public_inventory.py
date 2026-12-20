import hashlib
from pathlib import Path
import pytest
from support.public_inventory import verify_inventory

@pytest.mark.parametrize('mutation',['clean','extra','remove_entry_and_edit','missing','content','traversal','absolute','backslash'])
def test_exact_public_inventory(tmp_path,mutation):
    names=['README.md','scripts/verify_public_export.py','support/public_inventory.py']
    for name in names:
        p=tmp_path/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'fixture\n')
    m={'sha256':{name:hashlib.sha256((tmp_path/name).read_bytes()).hexdigest() for name in names}}
    if mutation=='extra':(tmp_path/'extra-unexpected.md').write_bytes(b'extra')
    if mutation=='remove_entry_and_edit':del m['sha256']['README.md'];(tmp_path/'README.md').write_bytes(b'changed')
    if mutation=='missing':(tmp_path/'README.md').unlink()
    if mutation=='content':(tmp_path/'README.md').write_bytes(b'changed')
    if mutation in ('traversal','absolute','backslash'):m['sha256'][{'traversal':'../x','absolute':'/x','backslash':'x\\y'}[mutation]]='0'*64
    if mutation=='clean':
        verify_inventory(tmp_path,m)
        p=tmp_path/'__pycache__/allowed.pyc';p.parent.mkdir();p.write_bytes(b'cache')
        verify_inventory(tmp_path,m)
    else:
        with pytest.raises(AssertionError):verify_inventory(tmp_path,m)
