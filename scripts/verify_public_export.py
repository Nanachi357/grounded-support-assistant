import json
from pathlib import Path
from support.public_inventory import verify_inventory
r=Path(__file__).resolve().parents[1]
verify_inventory(r,json.loads((r/'PUBLIC-EXPORT.json').read_text(encoding='utf-8')))
print('Public derivative exact inventory PASS')
