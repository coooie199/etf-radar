"""Publish only failure metadata on the unchanged checked-in validated dataset."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
p=ROOT/'update-failure.json'
if p.exists():
    state=json.loads(p.read_text(encoding='utf8'))
    (ROOT/'data/public/modules/DAILY_UPDATE_STATUS.json').write_text(json.dumps(state,ensure_ascii=False),encoding='utf8')
