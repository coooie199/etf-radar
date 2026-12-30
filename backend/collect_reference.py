"""只读采集参考站公开接口，保留原始响应；不混入净值口径雷达。"""
import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from inspect_reference import fetch, URL

ROOT = Path(__file__).resolve().parent
ENDPOINTS = ['flow-overview', 'index-shares', 'market-history']


def collect():
    now = datetime.now(timezone.utc)
    run = ROOT / 'raw' / now.strftime('%Y%m%dT%H%M%S%fZ')
    run.mkdir(parents=True, exist_ok=True)
    report = {'retrieved_at': now.isoformat(), 'source': URL, 'status': 'reference_only', 'results': []}
    for endpoint in ENDPOINTS:
        url = URL + 'api/' + endpoint
        try:
            raw = fetch(url)
            payload = json.loads(raw)
            (run / (endpoint + '.json')).write_text(raw, encoding='utf-8')
            report['results'].append({'endpoint': endpoint, 'url': url, 'ok': True,
                                      'keys': list(payload)[:40] if isinstance(payload, dict) else None,
                                      'bytes': len(raw.encode('utf-8'))})
        except Exception as error:
            report['results'].append({'endpoint': endpoint, 'url': url, 'ok': False, 'error': str(error)})
    (run / 'manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--interval', type=int, default=0, help='0=单次；持续运行时至少300秒')
    args = parser.parse_args()
    if args.interval and args.interval < 300:
        parser.error('更新间隔不能小于300秒')
    while True:
        collect()
        if not args.interval:
            break
        time.sleep(args.interval)
