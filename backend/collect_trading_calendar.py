"""Refresh an independent trading calendar, not a list of received share dates."""
import hashlib,json
from datetime import datetime,timezone
from pathlib import Path
import akshare as ak
ROOT=Path(__file__).resolve().parent
def main():
    frame=ak.tool_trade_date_hist_sina();dates=sorted({str(d) for d in frame.iloc[:,0]})
    if len(dates)<8000:raise ValueError('Trading calendar response appears incomplete')
    output={'dates':dates,'source':'https://finance.sina.com.cn/realstock/company/klc_td_sh.txt',
            'retrieved_at':datetime.now(timezone.utc).isoformat(),'role':'secondary_exchange_calendar_not_share_observation_dates',
            'normalized_dates_sha256':hashlib.sha256(json.dumps(dates).encode()).hexdigest()}
    (ROOT/'trading-calendar-secondary.json').write_text(json.dumps(output,ensure_ascii=False),encoding='utf8')
    print({'calendar_dates':len(dates),'last':dates[-1]})
if __name__=='__main__':main()
