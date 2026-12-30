"""逐只ETF同日净值与拆分分红原始记录；缺失不回填前日净值。"""
import json,re,html,math,argparse
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timezone
from exchange_probe import read
from build_universe import cached,ROOT

OUT=ROOT/'fund-history';OUT.mkdir(exist_ok=True)
def one(item):
    code=item['code'];path=OUT/(code+'.json')
    if path.exists():return json.loads(path.read_text(encoding='utf8'))
    rows=[];total=None;urls=[]
    for page in range(1,25):
        url=f'https://api.fund.eastmoney.com/f10/lsjz?fundCode={code}&pageIndex={page}&pageSize=20&startDate=2025-12-11&endDate=2026-12-18'
        nav=cached('nav-'+code if page==1 else 'nav-'+code+'-page-'+str(page),url,f'https://fundf10.eastmoney.com/jjjz_{code}.html')
        inner=nav.get('Data')
        if not isinstance(inner,dict) or not isinstance(inner.get('LSJZList'),list):raise ValueError('净值数据结构错误')
        batch=inner['LSJZList'];urls.append(url);rows.extend(batch)
        count=nav.get('TotalCount')
        if not isinstance(count,int) or count<0:raise ValueError('TotalCount无效')
        if total is None:total=count
        elif total!=count:raise ValueError('分页期间TotalCount变化')
        if len(rows)>=total:break
    if len(rows)!=total or len({x.get('FSRQ') for x in rows})!=len(rows):raise ValueError('净值分页不完整或日期重复')
    if any(not x.get('FSRQ') or not x.get('DWJZ') or float(x['DWJZ'])<=0 for x in rows):raise ValueError('净值日期或数值无效')
    dates=[x['FSRQ'] for x in rows]
    if dates!=sorted(dates,reverse=True) or any(not '2025-12-11'<=d<='2026-12-18' for d in dates):raise ValueError('净值日期乱序或超出目标区间')
    events_url=f'https://fundf10.eastmoney.com/fhsp_{code}.html'
    rawpath=OUT/(code+'-events.html')
    if rawpath.exists():raw=rawpath.read_text(encoding='utf8')
    else:
        raw=read(events_url,'https://fund.eastmoney.com/');rawpath.write_text(raw,encoding='utf8')
    event_rows=[]
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>',raw,re.S):
        text=html.unescape(re.sub('<[^>]*>',' ',tr))
        if re.search(r'\d{4}-\d{2}-\d{2}',text) and ('折算' in text or '拆分' in text or '分红' in text or '派现' in text):
            event_rows.append(' '.join(text.split()))
    split_dates=[]
    for tr in event_rows:
        if '折算' in tr or '拆分' in tr:
            split_dates.extend(re.findall(r'\d{4}-\d{2}-\d{2}',tr))
    result={'code':code,'nav_sources':urls,'nav_rows':rows,'nav_total_count':total,'events_source':events_url,'events_rows':event_rows,'split_dates_unconfirmed':sorted(set(split_dates)),'events_page_valid':'拆分' in raw and '分红' in raw,'retrieved_at':datetime.now(timezone.utc).isoformat()}
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    return result
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--codes',help='逗号分隔的ETF代码；不填则全量');args=parser.parse_args()
    universe=json.loads((ROOT/'universe.json').read_text(encoding='utf8'))['universe']
    if args.codes:universe=[x for x in universe if x['code'] in set(args.codes.split(','))]
    errors=[];ok=0
    with ThreadPoolExecutor(max_workers=6) as pool:
        jobs={pool.submit(one,i):i['code'] for i in universe}
        for n,future in enumerate(as_completed(jobs),1):
            try:future.result();ok+=1
            except Exception as e:errors.append({'code':jobs[future],'error':str(e)})
            if n%100==0:print('NAV/events',n,'/',len(universe),'errors',len(errors),flush=True)
    (ROOT/'fund-history-status.json').write_text(json.dumps({'ok':ok,'errors':errors},ensure_ascii=False,indent=2),encoding='utf8')
    print('DONE',ok,'errors',len(errors),flush=True)
if __name__=='__main__':main()
