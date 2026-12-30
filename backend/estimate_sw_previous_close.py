"""Separate retrospective SW prior-close estimates. Never edits price history."""
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    data = json.loads((ROOT / 'sw-industry-price-history.json').read_bytes())
    calendar = json.loads((ROOT / 'trading-calendar-secondary.json').read_bytes())['dates']
    start, end = data['range']
    days = sorted({d for d in calendar if start <= d <= end})
    counts = Counter()
    estimates, errors = [], []
    for index in data['records']:
        code, prices = index['code'], index['prices']
        raw_file = ROOT / 'industry-prices' / (code + '-raw.json')
        raw = raw_file.read_bytes()
        if hashlib.sha256(raw).hexdigest() != index['response_sha256']:
            errors.append({'code':code, 'reason':'hash mismatch'})
            continue
        rows = json.loads(raw, parse_float=D)['data']
        dates = [r['bargaindate'][:10] for r in rows]
        if len(set(dates)) != len(dates) or any(r['swindexcode'] != code for r in rows):
            errors.append({'code':code, 'reason':'duplicate dates or mixed symbols'})
            continue
        by_day = dict(zip(dates, rows))
        for prior, day in zip(days, days[1:]):
            row = by_day.get(day)
            if not row or day not in prices or any(row.get(k) is None for k in ('closeindex','hike','markup')):
                continue
            close, change, pct = (D(row[k]) for k in ('closeindex','hike','markup'))
            previous = close - change
            if close != D(prices[day]) or previous <= 0:
                continue
            if prior in prices:
                counts[abs(previous - D(prices[prior]))] += 1
                continue
            # An omitted day is only eligible when the immediately preceding
            # and following sessions are unambiguous in the exchange calendar.
            if prior in by_day or (100 * change / previous).quantize(D('.01'),rounding=ROUND_HALF_UP) != pct:
                continue
            estimates.append({
                'code':code,'sector':index['sector'],'date':prior,
                'estimated_close':str(previous),'evidence_date':day,
                'closeindex':str(close),'hike':str(change),'markup_pct':str(pct),
                'source':index['source'],'retrieved_at':index['retrieved_at'],
                'raw_file':raw_file.relative_to(ROOT).as_posix(),'sha256':index['response_sha256']
            })
    result = {
        'generated_at_utc':datetime.now(timezone.utc).isoformat(),'range':[start,end],
        'method':'following trading session closeindex minus signed hike in index points; rounded markup cross-check',
        'directly_disclosed':False,'retrospective_only':True,'usable_for_point_in_time':False,
        'validation':{'comparisons':sum(counts.values()),'exact':counts[D(0)],
                      'absolute_point_error_counts':{str(k):v for k,v in counts.items()},
                      'max_observed_point_error':str(max(counts)) if counts else None},
        'records':sorted(estimates,key=lambda r:(r['date'],r['code'])),'errors':errors
    }
    (ROOT / 'sw-previous-close-estimates.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    print({'estimates':len(estimates),'errors':errors,**result['validation']})


if __name__ == '__main__':
    main()
