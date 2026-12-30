"""Only applied human approvals affect calculations, with a dated boundary."""
import json
from functools import lru_cache
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def records():
    path=ROOT/'human-approved-mappings.json'
    return _read(path.stat().st_mtime_ns,path.stat().st_size) if path.exists() else []
@lru_cache(maxsize=2)
def _read(stamp,size):return json.loads((ROOT/'human-approved-mappings.json').read_text(encoding='utf8'))['records']
def active(code,day):
    rows=[r for r in records() if r['etf_code']==code and r['effective_from']<=day]
    return max(rows,key=lambda r:r['effective_from']) if rows else None
def changed(code,start,end):
    return any(r['etf_code']==code and start<r['effective_from']<=end for r in records())
def merge_ledger(rows,day):
    from code_identity import index_identity
    for r in rows:
        p=active(r['etf_code'],day)
        if not p:continue
        target=p['target'];identity=index_identity(target['index_code'],target['provider'])
        r.update(index_code=target['index_code'],index_name=p['index_name'],index_identity=identity,
            verification_status='verified',mapping_conflict=False,pending_review=None,
            mapping_source=p['source'],provider_source=target['source'],effective_from=p['effective_from'],
            mapping_status='human_confirmed_evidence',relation_type='tracking_or_candidate',
            review_proposal_id=p['proposal_id'],historical_validity='confirmed_from_effective_date_only',
            sw_membership_join=None,provisional_sector=None,sector_status='requires_weight_join',
            relation_note='人工确认的发行人资料与目录对应；行业按实际成分权重分配，生效前不倒填。')
def seed_groups(groups):
    """Include newly verified funds once. Existing funds retain original base mapping."""
    present={m['code'] for group in groups.values() for m in group}
    for p in records():
        code=p['etf_code']
        if code in present:continue
        t=p['target'];before=p['before'];key=t['index_code']
        groups[key].append({'code':code,'listed':p['effective_from'],'provider':t['provider'],
            'index_name':p['index_name'],'index_class':'CNI' if t['provider']=='CNI' else 'Thematic',
            'mapping_evidence':'human_confirmed_from_effective_date'})
        present.add(code)
def map_member(code,day,current):
    p=active(code,day)
    return {**current,'provider':p['target']['provider'],'index_code':p['target']['index_code'],'index_name':p['index_name']} if p else current
