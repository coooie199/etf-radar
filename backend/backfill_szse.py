import json,hashlib
from pathlib import Path
from datetime import date,timedelta,datetime,timezone
from urllib.request import Request,urlopen
from urllib.parse import urlencode
import pandas as pd

ROOT=Path(__file__).resolve().parent;OUT=ROOT/'industry-raw'
def main():
    start=date(2025,12,11);end=date(2026,12,18);rows=[]
    while start<=end:
        stop=min(start+timedelta(days=89),end)
        key=f'szse-{start}-{stop}'
        path=OUT/(key+'.xlsx')
        url='https://www.szse.cn/api/report/ShowReport?'+urlencode({'SHOWTYPE':'xlsx','CATALOGID':'scsj_fund_jjgm','TABKEY':'tab1','txtStart':start.isoformat(),'txtEnd':stop.isoformat(),'jjlb':'ETF'})
        if not path.exists():
            with urlopen(Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':'https://www.szse.cn/'}),timeout=60) as response:raw=response.read()
            path.write_bytes(raw)
            (OUT/(key+'.meta.json')).write_text(json.dumps({'url':url,'retrieved_at':datetime.now(timezone.utc).isoformat(),'sha256':hashlib.sha256(raw).hexdigest()}),encoding='utf8')
        frame=pd.read_excel(path,dtype=str)
        if '基金规模(份)' not in frame:raise ValueError('Excel单位改变，停止')
        for item in frame.to_dict('records'):
            if not start.isoformat()<=item['日期']<=stop.isoformat():raise ValueError('区间越界')
            rows.append({'date':item['日期'],'code':item['基金代码'],'shares':item['基金规模(份)'],'source':url})
        print(key,len(frame),flush=True)
        start=stop+timedelta(days=1)
    if len({(r['date'],r['code']) for r in rows})!=len(rows):raise ValueError('重复记录')
    (ROOT/'szse-shares.json').write_text(json.dumps(rows,ensure_ascii=False),encoding='utf8')
    print('SZSE total',len(rows),flush=True)
if __name__=='__main__':main()
