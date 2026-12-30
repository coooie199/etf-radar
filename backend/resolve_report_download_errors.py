"""Record targeted cache recovery without erasing the collector's first errors."""
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
plan_path = root / 'historical-holdings' / 'report-plan.json'
plan = json.loads(plan_path.read_text(encoding='utf-8'))
documents = root / 'announcement-evidence' / 'documents'
ids = {'AN202603271820805944', 'AN202603301820866251', 'AN202510271770089239'}
resolved = list(plan.get('resolved_download_errors', []))
for error in plan['errors']:
    if error.get('id') not in ids:
        continue
    identifier = error['id']
    pdf = documents / (identifier + '.pdf')
    txt = documents / (identifier + '.txt')
    raw = pdf.read_bytes()
    text = txt.read_text(encoding='utf-8')
    if not raw.startswith(b'%PDF-') or len(text.strip()) < 100:
        raise ValueError(f'Invalid recovered cache: {identifier}')
    resolved.append({'document_id': identifier, 'initial_error': error['error'],
                     'pdf_sha256': hashlib.sha256(raw).hexdigest(),
                     'text_sha256': hashlib.sha256(txt.read_bytes()).hexdigest(),
                     'text_characters': len(text)})
if {r['document_id'] for r in resolved} != ids:
    raise ValueError('Expected three recovered download errors in final collector plan')
plan['errors'] = [e for e in plan['errors'] if e.get('id') not in ids]
plan['resolved_download_errors'] = resolved
plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding='utf-8')
(root / 'historical-holdings' / 'report-retry-resolution.json').write_text(
    json.dumps(resolved, ensure_ascii=False, indent=2), encoding='utf-8')
print({'resolved_download_errors': len(resolved), 'remaining_plan_errors': len(plan['errors'])})
