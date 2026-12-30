"""Classify QDII one-trading-day NAV lag without manufacturing observations."""
import json,sqlite3
from pathlib import Path
from fund_status import delist_dates,lifecycle
ROOT=Path(__file__).resolve().parent
def main():
    db=sqlite3.connect(ROOT/'history.sqlite');days=[r[0] for r in db.execute('select distinct date from shares order by date')]
    day=days[-1]
    calendar=ROOT/'trading-calendar-secondary.json'
    previous=max(d for d in json.loads(calendar.read_text(encoding='utf8'))['dates'] if d<day) if calendar.exists() else days[-2]
    delisted=delist_dates();records=[]
    profiles={p.stem:json.loads(p.read_text(encoding='utf8')) for p in (ROOT/'profiles').glob('*.json')}
    for code in [r[0] for r in db.execute('select s.code from shares s left join nav n on n.code=s.code and n.date=s.date where s.date=? and n.code is null',(day,))]:
        last=db.execute('select max(date) from nav where code=? and date<=?',(code,day)).fetchone()[0]
        profile=profiles.get(code,{})
        overseas='海外股票' in (profile.get('fund_type') or '')
        state=lifecycle(code,day)
        status=state if state!='active' else 'nav_pending_t1' if overseas and last==previous else 'nav_missing_requires_review'
        records.append({'code':code,'date':day,'last_nav_date':last,'status':status,'overseas_profile_evidence':profile.get('source'),
                        'note':'Pending classification is a profile/date rule, not proof of a legal disclosure deadline.'})
    out={'as_of':day,'previous_trading_day':previous,'records':records,'delisted_codes':delisted,'no_nav_substitution':True}
    (ROOT/'nav-pending-audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    (ROOT.parent/'data/generated/nav-pending-audit.js').write_text('window.NAV_PENDING='+json.dumps(out,ensure_ascii=False,separators=(',',':'))+';',encoding='utf8')
    from collections import Counter
    counts=dict(Counter(r['status'] for r in records))
    (ROOT.parent/'reports'/'NAV_PENDING_AUDIT.md').write_text('# 净值待披露与退市分类\n\n'+str(counts)+'\n\n按海外股票基金资料与最近净值日期判定待补数；正式五日申赎仍只使用同日净值。退市基金保留历史，但在生效日起退出当日活跃成员。跨退市窗口采用存续成员可比子集，并非已观察完整市场资金。\n',encoding='utf8')
    print(counts);db.close()
if __name__=='__main__':main()
