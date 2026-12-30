"""Only evidence-confirmed dated events may change calculation inputs."""
import json
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path
from functools import lru_cache
ROOT=Path(__file__).resolve().parent
@lru_cache(maxsize=2)
def _registry(stamp):
    return json.loads((ROOT/'critical-event-registry.json').read_text(encoding='utf8'))['events']
def confirmed_events():
    path=ROOT/'critical-event-registry.json'
    return [e for e in _registry((path.stat().st_mtime_ns,path.stat().st_size)) if e['status']=='confirmed'] if path.exists() else []
def pending_split_dates():
    path=ROOT/'critical-event-registry.json'
    rows=json.loads(path.read_text(encoding='utf8'))['events'] if path.exists() else []
    return {(e['etf_code'],e['effective_date']) for e in rows if e['kind']=='share_conversion' and e['status']=='needs_review' and e.get('effective_date') and e.get('unique_etf_identity_confirmed')}
def split_factors():
    rows=json.loads((ROOT/'corporate-actions-machine-checked.json').read_text(encoding='utf8'))['records']
    values={(r['code'],r['effective_date']):D(r['shares_per_old_share']) for r in rows if r.get('verification_status','').startswith('issuer_announcement_')}
    for row in confirmed_events():
        if row['kind']!='share_conversion':continue
        key=(row['etf_code'],row['effective_date']);factor=D(row['shares_per_old_share'])
        if key in values and values[key]!=factor:raise ValueError('Conflicting confirmed share conversion')
        values[key]=factor
    return values
def mapping_at(code,day,current,events):
    changes=sorted([e for e in events if e['etf_code']==code and e['kind']=='tracking_index_change' and e['status']=='confirmed'],key=lambda e:e['effective_date'])
    if not changes:return current
    result={**current,**changes[0]['before_index']}
    for event in changes:
        if day<event['effective_date']:break
        result.update(event['after_index'])
    return result
def dated_groups(groups,day,events=None):
    events=confirmed_events() if events is None else events;out=defaultdict(list)
    for code,members in groups.items():
        for member in members:
            mapped=mapping_at(member['code'],day,{'index_code':code,'provider':member['provider'],'index_name':member['index_name']},events)
            from review_overrides import map_member
            mapped=map_member(member['code'],day,mapped)
            out[mapped['index_code']].append({**member,'provider':mapped['provider'],'index_name':mapped['index_name']})
    for code,rows in out.items():
        if len({r['provider'] for r in rows})>1:raise ValueError('Cross-provider code collision: '+code)
    return out
def window_mapping_changed(code,baseline,end,events=None):
    from review_overrides import changed
    if changed(code,baseline,end):return True
    return any(e['etf_code']==code and e['kind']=='tracking_index_change' and e['status']=='confirmed' and baseline<e['effective_date']<=end for e in (confirmed_events() if events is None else events))
def prior_report_after_event(report,code,day,events):
    from review_overrides import changed
    if changed(code,report['economic_date'],day):return False
    # Old holdings may not describe a transformed fund after its switch.
    return not any(e['etf_code']==code and e['kind']=='tracking_index_change' and e['status']=='confirmed' and report['economic_date']<e['effective_date']<=day for e in events)
