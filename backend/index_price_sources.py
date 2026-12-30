"""Load audited supplementary daily closes. Keep CSI precedence across rebuilds."""
from pathlib import Path
from datetime import datetime
from decimal import Decimal as D
import hashlib, json

ROOT=Path(__file__).resolve().parent
FILES={'CSIR':'alt-csi-candidates.json','SSE':'alt-official-candidates.json','SZSE':'alt-official-szse-candidates.json','EM':'alt-market-candidates.json'}
NAMES={'CSIR':'中证区间行情','SSE':'上交所','SZSE':'深交所','EM':'东方财富','TX':'腾讯财经','CSI':'中证','CNI':'国证'}

def supplement(db):
    archive=ROOT/'supplements'/'index-closes'
    archive.mkdir(exist_ok=True,parents=True)
    for kind,file in FILES.items():
        if not (ROOT/file).exists():continue
        raw=(ROOT/file).read_bytes()
        target=archive/(kind+'-'+hashlib.sha256(raw).hexdigest()+'.json')
        if not target.exists():target.write_bytes(raw)
    calendar=set(json.loads((ROOT/'trading-calendar-secondary.json').read_text(encoding='utf8'))['dates'])
    choices={}; conflicts=[]; issues={}
    for file in sorted(archive.glob('*.json')):
        kind=file.name.split('-')[0]
        if kind not in FILES:continue
        data=json.loads(file.read_bytes())
        for code in data.get('deferred',[]):
            issues.setdefault(code,{})[kind]='deferred_after_access_limit'
        for err in data.get('issues',data.get('errors',[])):
            issues.setdefault(err['code'],{})[kind]=err.get('error','unavailable')
        for r in data['records']:
            code=r['code']
            source='TX' if r.get('source_kind')=='tencent' else kind
            proof=(ROOT/r['evidence_file']).read_bytes()
            if hashlib.sha256(proof).hexdigest()!=r['sha256']:raise ValueError('Evidence changed '+code)
            if not db.execute('SELECT 1 FROM idx WHERE code=? LIMIT 1',(code,)).fetchone():continue
            for p in r['points']:
                day=datetime.strptime(p['tradeDate'],'%Y%m%d').date().isoformat()
                v=D(str(p['close']))
                if p['indexCode']!=code or day not in calendar or not v.is_finite() or v<=0:
                    raise ValueError('Invalid supplementary close '+code+' '+day)
                choices.setdefault((code,day),[]).append(dict(code=code,date=day,kind=source,close=str(v),
                     source=r['source'],evidence=r['evidence_file'],sha256=r['sha256']))
    selected=[]
    for key,rows in sorted(choices.items()):
        official=db.execute('SELECT close FROM idx WHERE code=? AND date=?',key).fetchone()
        rows.sort(key=lambda r:list(NAMES).index(r['kind']))
        best=rows[0];v=D(official[0] if official else best['close'])
        if any(abs(D(r['close'])-v)>D('.01') for r in rows):
            conflicts.append(dict(code=key[0],date=key[1],official=official,choices=rows))
            if not official and any(D(r['close'])!=v and r['kind']==best['kind'] for r in rows):continue
        if official:continue
        db.execute('INSERT INTO idx VALUES(?,?,?,?)',(*key,best['close'],best['kind']+'|'+best['source']))
        selected.append(best)
    report={'records':selected,'conflicts':conflicts,'issues':issues}
    (ROOT/'index-close-supplements.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    return len(selected)
