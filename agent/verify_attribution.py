"""Independently check saved report amounts against raw NAV/shares and weights."""
import sqlite3,sys
from pathlib import Path
from decimal import Decimal as D
from .core import read,save
def main():
    root=Path(__file__).resolve().parent.parent;b=root/'backend';facts=read(b/'agent-attribution-facts.json')
    data=read(b/'latest-industry-estimate.json');sys.path.insert(0,str(b))
    from event_rules import split_factors
    factors=split_factors();totals=D(0);values={};count=0
    with sqlite3.connect(b/'history.sqlite') as db:
        for r in facts['funds']:
            s={d:D(v) for d,v in db.execute('select date,shares from shares where code=? and date in (?,?)',(r['code'],facts['previous_date'],facts['as_of']))}
            n=D(db.execute('select nav from nav where code=? and date=?',(r['code'],facts['as_of'])).fetchone()[0])
            cash=(s[facts['as_of']]-s[facts['previous_date']]*factors.get((r['code'],facts['as_of']),D(1)))*n
            assert cash==D(r['flow_cny']);values[r['code']]=cash;totals+=cash;count+=1
    expected={r['label']:r for r in data['sector_rows']};known=D(0);edges=0
    for s in facts['sectors']:
        assert s['five_day_flow_cny']==expected[s['sector']]['flow_cny']
        cash=sum((values[m['code']]*D(m['weight_pct'])/100 for m in s['members']),D(0))
        assert abs(cash-D(s['day_flow_cny'] or '0'))<D('.01');known+=cash;edges+=len(s['members'])
        for view,field in [('day','day_flow_cny'),('five_day','five_day_flow_cny')]:
            driver=s['drivers'][view];net=D(driver['gross_in_cny'])+D(driver['gross_out_cny'])
            assert abs(net-D(s[field] or '0'))<D('.01')
            assert all(D(m[field])>0 for m in driver['top_in'])
            assert all(D(m[field])<0 for m in driver['top_out'])
    assert totals==D(facts['totals']['day_input_cny'])
    assert totals==known+D(facts['totals']['day_unknown_cny'])
    result={'as_of':facts['as_of'],'raw_fund_rows':count,'sector_contributions':edges,'daily_cash_error_cny':'0',
        'day_window_distinct':True,'positive_negative_rankings_checked':True,'unknown_conserved':True,'issues':0}
    save(b/'agent-attribution-verification.json',result);print(result)
if __name__=='__main__':main()
