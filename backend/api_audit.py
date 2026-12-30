"""Read-only live API audit. Run from project root: python backend/api_audit.py."""
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'audit-evidence' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
OUT.mkdir(parents=True, exist_ok=True)
SSE = 'https://query.sse.com.cn/commonQuery.do?' + urlencode({'isPagination':'true','pageHelp.pageSize':'10000','pageHelp.pageNo':'1','sqlId':'COMMON_SSE_ZQPZ_ETFZL_XXPL_ETFGM_SEARCH_L','STAT_DATE':'2026-12-18'})
SZLIST = 'https://fund.szse.cn/api/report/ShowReport/data?' + urlencode({'SHOWTYPE':'JSON','CATALOGID':'1000_lf','TABKEY':'tab1','PAGENO':'1','selectJjlb':'ETF'})
SZHIST = 'https://www.szse.cn/api/report/ShowReport/data?' + urlencode({'SHOWTYPE':'JSON','CATALOGID':'scsj_fund_jjgm','TABKEY':'tab1','txtDm':'159995','txtStart':'2026-12-11','txtEnd':'2026-12-18','jjlb':'ETF','PAGENO':'1'})
CSIPERF = 'https://www.csindex.com.cn/csindex-home/perf/index-perf?indexCode=H30184&startDate=20261211&endDate=20261218'
CSIMAP = 'https://www.csindex.com.cn/csindex-home/index-list/queryByIndexCode/H30184'
NAV = 'https://api.fund.eastmoney.com/f10/lsjz?fundCode=512480&pageIndex=1&pageSize=20'
NAVBAD = 'https://api.fund.eastmoney.com/f10/lsjz?fundCode=512480&pageIndex=1&pageSize=400&startDate=2025-12-11&endDate=2026-12-18'
CASES = [
    ('sse_shares', SSE, 'https://www.sse.com.cn/'),
    ('szse_list', SZLIST, 'https://fund.szse.cn/'),
    ('szse_history', SZHIST, 'https://www.szse.cn/market/fund/volume/etf/index.html'),
    ('csi_history', CSIPERF, 'https://www.csindex.com.cn/'),
    ('csi_mapping', CSIMAP, 'https://www.csindex.com.cn/'),
    ('em_profile', 'https://fundf10.eastmoney.com/jbgk_512480.html', 'https://fund.eastmoney.com/'),
    ('em_nav', NAV, 'https://fundf10.eastmoney.com/jjjz_512480.html'),
    ('em_nav_510050', 'https://api.fund.eastmoney.com/f10/lsjz?fundCode=510050&pageIndex=1&pageSize=20', 'https://fundf10.eastmoney.com/jjjz_510050.html'),
    ('em_nav_510300', 'https://api.fund.eastmoney.com/f10/lsjz?fundCode=510300&pageIndex=1&pageSize=20', 'https://fundf10.eastmoney.com/jjjz_510300.html'),
    ('em_nav_date_query', NAVBAD, 'https://fundf10.eastmoney.com/jjjz_512480.html'),
    ('em_events', 'https://fundf10.eastmoney.com/fhsp_512480.html', 'https://fund.eastmoney.com/'),
    ('reference_overview', 'https://dog.etftrack.cc.cd/api/flow-overview', 'https://dog.etftrack.cc.cd/'),
    ('reference_shares', 'https://dog.etftrack.cc.cd/api/index-shares', 'https://dog.etftrack.cc.cd/'),
    ('reference_market', 'https://dog.etftrack.cc.cd/api/market-history', 'https://dog.etftrack.cc.cd/'),
]


def inspect(name, url, referer):
    start = time.perf_counter()
    result = {'name':name,'url':url,'method':'GET','request_headers':{'User-Agent':'Mozilla/5.0','Referer':referer},'tested_at':datetime.now(timezone.utc).isoformat()}
    try:
        request = Request(url, headers=result['request_headers'])
        with urlopen(request, timeout=30) as response:
            raw = response.read(10_000_001)
            result['http_status'] = response.status
            result['response_headers'] = dict(response.headers)
        if len(raw)>10_000_000:raise ValueError('response exceeds 10 MB')
        (OUT/(name+'.raw')).write_bytes(raw)
        result['raw_file'] = str((OUT/(name+'.raw')).relative_to(ROOT))
        result['sha256'] = hashlib.sha256(raw).hexdigest()
        result['bytes'] = len(raw)
        content = raw.decode('utf-8', errors='replace')
        if name in ('em_profile','em_events'):
            valid = '<html' in content.lower()
            result.update(parsed_type='HTML',key_fields=['跟踪标的'] if name=='em_profile' else ['份额拆分','分红'],record_count=None)
            if name=='em_profile':valid &= '跟踪标的' in content
            else:valid &= '份额拆分' in content or '分红' in content
        else:
            data = json.loads(content)
            result['parsed_type'] = type(data).__name__
            if name=='sse_shares':
                rows=data.get('result'); valid=isinstance(rows,list) and len(rows)>0 and all(x.get('STAT_DATE')=='2026-12-18' and x.get('SEC_CODE') and x.get('TOT_VOL') for x in rows)
                result.update(record_count=len(rows) if isinstance(rows,list) else None,key_fields=['SEC_CODE','STAT_DATE','TOT_VOL'])
            elif name in ('szse_list','szse_history'):
                block=data[0] if isinstance(data,list) and data else {}
                rows=block.get('data'); valid=isinstance(rows,list) and len(rows)>0 and isinstance(block.get('metadata'),dict)
                result.update(record_count=len(rows) if isinstance(rows,list) else None,total_count=block.get('metadata',{}).get('recordcount'),key_fields=list(rows[0]) if rows else [])
            elif name in ('csi_history','csi_mapping'):
                rows=data.get('data'); valid=data.get('code')=='200' and isinstance(rows,list) and len(rows)>0
                result.update(record_count=len(rows) if isinstance(rows,list) else None,key_fields=list(rows[0]) if rows else [])
            elif name.startswith('em_nav'):
                inner=data.get('Data') if isinstance(data,dict) else None
                rows=inner.get('LSJZList') if isinstance(inner,dict) else None
                valid=isinstance(rows,list) and len(rows)>0 and all(x.get('FSRQ') and x.get('DWJZ') for x in rows)
                result.update(record_count=len(rows) if isinstance(rows,list) else None,total_count=data.get('TotalCount'),data_is_null=inner is None,key_fields=list(rows[0]) if rows else [])
            else:
                valid=isinstance(data,dict) and bool(data)
                result.update(record_count=None,key_fields=list(data) if isinstance(data,dict) else [])
            if name=='reference_shares':
                rows=data.get('points'); valid &= isinstance(rows,list) and len(rows)>0
                result['record_count']=len(rows) if isinstance(rows,list) else None
            if name=='reference_overview':valid &= isinstance(data.get('etfs'),list)
        result['status'] = ('PARTIAL' if name in ('szse_list','em_profile','em_events') else 'PASS') if valid else 'FAIL'
    except (HTTPError, URLError, TimeoutError, ValueError, json.JSONDecodeError, KeyError, TypeError) as error:
        result['status']='FAIL';result['error']=str(error)
        if isinstance(error,HTTPError):result['http_status']=error.code
    result['elapsed_ms']=round((time.perf_counter()-start)*1000)
    return result


def main():
    rows=[]
    for case in CASES:
        result=inspect(*case);rows.append(result)
        print(result['name'],result['status'],result.get('http_status'),result.get('record_count'),flush=True)
    report={'generated_at':datetime.now(timezone.utc).isoformat(),'evidence_dir':str(OUT.relative_to(ROOT)),'endpoints':rows}
    (ROOT/'api-audit-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__':main()
