"""验证份额接口后发布前端快照；python backend/publish.py [--interval 900]。"""
import argparse
import json
import math
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from inspect_reference import fetch, URL

ROOT=Path(__file__).resolve().parent
DATA=ROOT.parent/'data'

def validate(payload):
    points=payload.get('points')
    if not isinstance(points,list) or not points: raise ValueError('缺少历史点位')
    previous=''
    for point in points:
        date=point.get('date','')
        if not re.fullmatch(r'\d{8}',date) or date<=previous: raise ValueError('日期重复或乱序')
        value=point.get('shares_yi')
        if not isinstance(value,(int,float)) or not math.isfinite(value) or value<0: raise ValueError('份额无效')
        previous=date
    return payload

def publish():
    now=datetime.now(timezone.utc).isoformat()
    directory=ROOT/'raw'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    directory.mkdir(parents=True)
    first=validate(json.loads(fetch(URL+'api/index-shares')))
    datasets=[]
    errors=[]
    for group in first['groups']:
        name=group['index_name']
        url=URL+'api/index-shares?'+urlencode({'group':name})
        try:
            payload=first if first['group']==name else validate(json.loads(fetch(url)))
            if payload['group']!=name: raise ValueError('响应分组不一致')
            (directory/f'group-{len(datasets):02d}.json').write_text(json.dumps(payload,ensure_ascii=False),encoding='utf8')
            datasets.append({'name':name,'source':url,'count':payload['etf_count'],'etfs':payload['etfs'],'points':payload['points'],'method':payload['method']})
        except Exception as error: errors.append({'group':name,'error':str(error)})
    result={'retrieved_at':now,'groups':datasets,'errors':errors,'supplements':[],'mode':'reference-shares'}
    supplement=ROOT/'supplements'/'manifest.json'
    if supplement.exists(): result['supplements']=json.loads(supplement.read_text(encoding='utf8'))
    (directory/'manifest.json').write_text(json.dumps(result,ensure_ascii=False),encoding='utf8')
    # 全部分组通过才替换已发布快照。失败时保留旧快照和错误证据。
    if errors or len(datasets)!=len(first['groups']): raise ValueError(f'发布中止: {errors}')
    DATA.mkdir(exist_ok=True)
    temp=DATA/'live.js.tmp'
    temp.write_text('window.LIVE_DATA='+json.dumps(result,ensure_ascii=False).replace('<','\\u003c')+';',encoding='utf8')
    temp.replace(DATA/'live.js')
    print(json.dumps({'published':True,'groups':len(datasets),'retrieved_at':now}),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--interval',type=int,default=0)
    args=parser.parse_args()
    if args.interval and args.interval<300: parser.error('最短间隔300秒')
    while True:
        try: publish()
        except Exception as error:
            print(str(error),flush=True)
            if not args.interval: raise
        if not args.interval: break
        time.sleep(args.interval)
