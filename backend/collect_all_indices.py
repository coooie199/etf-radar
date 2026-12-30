"""按官方ETF映射集合回填对应指数的年度收盘点位。"""
import json,argparse,time
from concurrent.futures import ThreadPoolExecutor,as_completed
from build_universe import cached,ROOT

def one(code):
    url=f'https://www.csindex.com.cn/csindex-home/perf/index-perf?indexCode={code}&startDate=20251211&endDate=20261218'
    result=cached('index-'+code,url,'https://www.csindex.com.cn/')
    rows=result['data']
    if any(x.get('indexCode')!=code or not x.get('tradeDate') or not x.get('close') for x in rows):raise ValueError('代码或点位无效')
    return {'code':code,'source':url,'points':rows}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--retry-errors',action='store_true',help='只重试上次失败项；首次403时停止，保留已有结果')
    args=parser.parse_args()
    maps=json.loads((ROOT/'official-mappings.json').read_text(encoding='utf8'))['records']
    codes=sorted({x['official_index_code'] for x in maps})
    if args.retry_errors:
        path=ROOT/'all-index-catalog.json'
        previous=json.loads(path.read_text(encoding='utf8'))
        successes={x['code']:x for x in previous['records']}
        failures={x['code']:x for x in previous['errors']}
        for code in sorted(failures):
            try:
                time.sleep(3)
                successes[code]=one(code)
                del failures[code]
                if len(successes)%10==0:
                    path.write_text(json.dumps({'records':list(successes.values()),'errors':list(failures.values())},ensure_ascii=False),encoding='utf8')
                print('recovered',code,flush=True)
            except Exception as error:
                failures[code]={'code':code,'error':str(error)}
                if '403' in str(error):
                    print('upstream 403; stopped without further requests',flush=True)
                    break
        path.write_text(json.dumps({'records':list(successes.values()),'errors':list(failures.values())},ensure_ascii=False),encoding='utf8')
        print('DONE',len(successes),'errors',len(failures),flush=True)
        return
    successes=[];errors=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs={pool.submit(one,code):code for code in codes}
        for n,f in enumerate(as_completed(jobs),1):
            try:successes.append(f.result())
            except Exception as error:errors.append({'code':jobs[f],'error':str(error)})
            if n%50==0:print('indices',n,'/',len(codes),'errors',len(errors),flush=True)
    (ROOT/'all-index-catalog.json').write_text(json.dumps({'records':successes,'errors':errors},ensure_ascii=False),encoding='utf8')
    print('DONE',len(successes),'errors',len(errors),flush=True)
if __name__=='__main__':main()
