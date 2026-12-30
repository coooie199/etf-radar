"""Bidirectional adapter between public shards and existing calculator JSON files."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent;P=ROOT/'data/public';B=ROOT/'backend'
def read(p):return json.loads(p.read_text(encoding='utf8'))
def dump(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,separators=(',',':')),encoding='utf8')
def registry():
    value=read(ROOT/'data/research/module-registry.json');value['PAST_EDGES']='industry-drilldown.json';return value
def restored(name,m):
    if name in m['snapshots']:
        data=read(P/'metadata'/(name+'.json'))
        data['snapshots']=[read(P/m['snapshots'][name].format(day=d['as_of'])) for d in m['dates'] if (P/m['snapshots'][name].format(day=d['as_of'])).exists()]
        return data
    return read(P/m['modules'][name])
def restore():
    m=read(P/'manifest.json')
    for name,path in registry().items():
        # Preserve canonical report holdings; the public summary has a separate filename.
        dump(B/path,restored(name,m))
def current():
    m=read(P/'manifest.json')
    return {name:read(B/path) if (B/path).exists() else restored(name,m) for name,path in registry().items()}
