"""Exact public export inventory, excluding only named local tool directories."""
import hashlib
import re
from pathlib import PurePosixPath

def local_artifact(parts):
    return parts[0] in {'.git', '.venv', '.pytest_cache', 'grounded_support_assistant.egg-info'} or '__pycache__' in parts[:-1]

def verify_inventory(root, manifest):
    entries = manifest['sha256']
    if not (isinstance(entries, dict) and {'README.md', 'scripts/verify_public_export.py', 'support/public_inventory.py'} <= set(entries)):
        raise AssertionError('Integrity check failed')
    for name, h in entries.items():
        p = PurePosixPath(name)
        if not (isinstance(name, str) and name == p.as_posix() and (not p.is_absolute())):
            raise AssertionError('Integrity check failed')
        if not (not any((x in ('', '..', '.') for x in name.split('/'))) and '\\' not in name and (':' not in name)):
            raise AssertionError('Integrity check failed')
        if not (name != 'PUBLIC-EXPORT.json' and (not local_artifact(p.parts))):
            raise AssertionError('Integrity check failed')
        if not re.fullmatch('[0-9a-f]{64}', h):
            raise AssertionError('Integrity check failed')
    actual = set()
    for p in root.rglob('*'):
        rel = p.relative_to(root)
        if not not p.is_symlink():
            raise AssertionError(str(rel))
        if p.is_file() and (not local_artifact(rel.parts)) and (rel.as_posix() != 'PUBLIC-EXPORT.json'):
            actual.add(rel.as_posix())
    if not actual == set(entries):
        raise AssertionError({'extra': sorted(actual - set(entries)), 'missing': sorted(set(entries) - actual)})
    for name, h in entries.items():
        p = root / name
        if not p.resolve().is_relative_to(root.resolve()):
            raise AssertionError('Integrity check failed')
        if not hashlib.sha256(p.read_bytes()).hexdigest() == h:
            raise AssertionError(name)
