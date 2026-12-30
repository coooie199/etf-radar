"""One-time migration registry, excluded from daily collection path."""
import json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
def main():
    registry={}
    for rel in re.findall(r'<script src="(data/generated/[^\"]+)"', (ROOT/'real-radar.html').read_text(encoding='utf8')):
        p=ROOT/rel;m=re.fullmatch(r'\s*window\.([A-Z_0-9]+)\s*=\s*(.*?)\s*;?\s*',p.read_text(encoding='utf8'),re.S)
        name='PAST_EDGES' if p.name=='industry-drilldown.js' else m[1];value=json.loads(m[2]);candidate=ROOT/'backend'/(p.stem+'.json')
        if candidate.exists() and candidate.stat().st_size<60_000_000 and json.loads(candidate.read_text(encoding='utf8'))==value:
            registry[name]=candidate.name
        else:
            path=ROOT/'backend'/('public-module-'+name+'.json');path.write_text(json.dumps(value,ensure_ascii=False,separators=(',',':')),encoding='utf8');registry[name]=path.name
    for base in (ROOT/'data/research',ROOT/'repository/data/research'):
        base.mkdir(parents=True,exist_ok=True);(base/'module-registry.json').write_text(json.dumps(registry,indent=2),encoding='utf8')
    print(registry)
if __name__=='__main__':main()
