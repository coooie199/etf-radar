"""Flag split-like share/NAV jumps for review, never infer an adjustment factor."""
import json
import sqlite3
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

ROOT=Path(__file__).resolve().parent
D=Decimal

def main():
    db=sqlite3.connect(ROOT/'history.sqlite')
    rows=defaultdict(list)
    for code,day,s,n in db.execute('''SELECT s.code,s.date,s.shares,n.nav FROM shares s
        JOIN nav n ON n.code=s.code AND n.date=s.date ORDER BY s.code,s.date'''):
        rows[code].append((day,D(s),D(n)))
    db.close()
    verified={(r['code'],r['effective_date']) for r in json.loads(
        (ROOT/'corporate-actions-machine-checked.json').read_text(encoding='utf8'))['records']
        if r.get('verification_status').startswith('issuer_announcement_')}
    candidates=[]
    for code,history in rows.items():
        for (before,shares0,nav0),(day,shares1,nav1) in zip(history,history[1:]):
            if not all((shares0,shares1,nav0,nav1)):continue
            share_ratio=shares1/shares0
            nav_ratio=nav1/nav0
            if not (share_ratio>=D('1.5') or share_ratio<=D('0.6666667')):continue
            if abs(share_ratio*nav_ratio-D(1))>D('0.03'):continue
            if (code,day) in verified:continue
            candidates.append({'code':code,'effective_date':day,'previous_date':before,
                               'share_ratio':str(share_ratio),'nav_ratio':str(nav_ratio),
                               'aum_ratio':str(share_ratio*nav_ratio),
                               'status':'suspected_requires_announcement_review'})
    output={'status':'candidate_screen_not_corporate_action_proof','candidates':candidates,
            'note':'Large inverse share/NAV movements with near-stable AUM are withheld from flow calculations until announcement verification.'}
    (ROOT/'share-nav-jump-candidates.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'candidate_count':len(candidates),'latest_candidate_date':max((r['effective_date'] for r in candidates),default=None)},ensure_ascii=False))

if __name__=='__main__':main()
