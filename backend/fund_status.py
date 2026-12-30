"""Dated lifecycle and pending NAV classifications; no price substitution."""
import json
from datetime import date,timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def delist_dates():
    values={r['code']:r['effective_date'] for r in json.loads((ROOT/'fund-lifecycle-events.json').read_text(encoding='utf8'))['records']
            if r['event']=='reported_delisting_and_liquidation'}
    from event_rules import confirmed_events
    for row in confirmed_events():
        if row['kind']=='delisting':values[row['etf_code']]=min(values.get(row['etf_code'],'9999-12-31'),row['effective_date'])
    return values
def active(code,day):
    return day<inactive_dates().get(code,'9999-12-31')
def inactive_dates():
    values=delist_dates()
    from event_rules import confirmed_events
    for e in confirmed_events():
        if e['kind']=='last_operation_date':
            day=(date.fromisoformat(e['effective_date'])+timedelta(days=1)).isoformat()
            values[e['etf_code']]=min(values.get(e['etf_code'],'9999-12-31'),day)
    return values
def lifecycle(code,day):
    if day>=delist_dates().get(code,'9999-12-31'):return 'delisted'
    if day>=inactive_dates().get(code,'9999-12-31'):return 'liquidating'
    return 'active'
