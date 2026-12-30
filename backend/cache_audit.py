"""Read-only cache classification. Does not delete or rewrite cached responses."""
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parent
CACHE=ROOT/'industry-raw'
counts=Counter(); invalid=Counter(); missing_meta=Counter(); hash_mismatch=Counter()
for path in CACHE.glob('*.json'):
    if path.name.endswith('.meta.json'):continue
    kind=path.name.split('-')[0];counts[kind]+=1
    raw=path.read_bytes()
    try:
        data=json.loads(raw)
        if kind=='nav':ok=isinstance(data.get('Data'),dict) and isinstance(data['Data'].get('LSJZList'),list) and bool(data['Data']['LSJZList'])
        elif kind in ('index','products'):ok=isinstance(data.get('data'),list) and bool(data['data'])
        elif kind=='sse':ok=isinstance(data.get('result'),list)
        elif kind=='szse':ok=isinstance(data,list) and bool(data) and isinstance(data[0].get('data'),list)
        else:ok=False
    except (ValueError,TypeError,AttributeError):ok=False
    if not ok:invalid[kind]+=1
    meta=path.with_name(path.stem+'.meta.json')
    if not meta.exists():missing_meta[kind]+=1
    else:
        try:
            expected=json.loads(meta.read_text(encoding='utf8'))['sha256']
            if hashlib.sha256(raw).hexdigest()!=expected:hash_mismatch[kind]+=1
        except (ValueError,KeyError):hash_mismatch[kind]+=1
report={'counts':dict(counts),'invalid':dict(invalid),'missing_meta':dict(missing_meta),'hash_mismatch':dict(hash_mismatch),'action':'read_only_no_deletion'}
(ROOT/'cache-audit-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(report,ensure_ascii=False))
