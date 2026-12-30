"""尝试净值、基金概况和分红拆分来源，保留响应。"""
import json
from pathlib import Path
from datetime import datetime, timezone
from urllib.request import Request, urlopen

OUT=Path(__file__).resolve().parent/'supplements'
OUT.mkdir(exist_ok=True)

def main():
    results=[]
    for code in ['510050','510300','512480']:
        endpoints={
            'nav':f'https://api.fund.eastmoney.com/f10/lsjz?fundCode={code}&pageIndex=1&pageSize=20',
            'profile':f'https://fundf10.eastmoney.com/jbgk_{code}.html',
            'events':f'https://fundf10.eastmoney.com/fhsp_{code}.html'}
        for kind,url in endpoints.items():
            row={'code':code,'kind':kind,'url':url,'retrieved_at':datetime.now(timezone.utc).isoformat()}
            try:
                req=Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':f'https://fundf10.eastmoney.com/jjjz_{code}.html'})
                with urlopen(req,timeout=15) as response:
                    raw=response.read().decode('utf-8',errors='replace')
                (OUT/f'{code}-{kind}.txt').write_text(raw,encoding='utf-8')
                if kind=='nav':
                    values=json.loads(raw).get('Data',{}).get('LSJZList',[])
                    row.update(ok=bool(values),count=len(values),rows=values)
                else:
                    row.update(ok=('<html' in raw.lower()),bytes=len(raw))
            except Exception as error:
                row.update(ok=False,error=str(error))
            results.append(row)
            print(code,kind,row['ok'],flush=True)
    (OUT/'manifest.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__':main()
