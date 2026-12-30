import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from datetime import datetime,timezone
from urllib.error import URLError,HTTPError

OUT=Path(__file__).resolve().parent/'exchange'
OUT.mkdir(exist_ok=True)
def read(url,referer):
    headers={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36','Referer':referer}
    try:
        with urlopen(Request(url,headers=headers),timeout=25) as r:return r.read().decode('utf8')
    except HTTPError:raise  # Respect explicit denial and rate limits.
    except (URLError,ConnectionError,TimeoutError):
        import requests
        response=requests.get(url,headers=headers,timeout=25)
        response.raise_for_status();return response.content.decode('utf8')
def main():
    for date in ['2026-12-18','2025-12-18']:
        params={'isPagination':'true','pageHelp.pageSize':'10000','pageHelp.pageNo':'1','sqlId':'COMMON_SSE_ZQPZ_ETFZL_XXPL_ETFGM_SEARCH_L','STAT_DATE':date}
        url='https://query.sse.com.cn/commonQuery.do?'+urlencode(params)
        try:
            raw=read(url,'https://www.sse.com.cn/');d=json.loads(raw)
            (OUT/f'sse-{date}.json').write_text(raw,encoding='utf8')
            print(json.dumps({'date':date,'count':len(d.get('result',[])),'sample':d.get('result',[])[:1]},ensure_ascii=True),flush=True)
        except Exception as e:print(date,str(e),flush=True)
if __name__=='__main__':main()
