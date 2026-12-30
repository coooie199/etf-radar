"""将原始份额、净值和指数点位统一入本地 SQLite；缺失保留缺失。"""
import json,sqlite3
from collections import Counter
from decimal import Decimal,InvalidOperation
from pathlib import Path
from build_universe import ROOT

def positive(value,allow_zero=False):
    x=Decimal(str(value).replace(',',''))
    if not x.is_finite() or x<0 or (x==0 and not allow_zero):raise ValueError('非正数或无效数值')
    return str(x)

def build():
    out=ROOT/'history.sqlite';temp=ROOT/'history.sqlite.tmp'
    if temp.exists():temp.unlink()
    db=sqlite3.connect(temp)
    db.executescript('''CREATE TABLE shares(code TEXT,date TEXT,shares TEXT,exchange TEXT,raw_value TEXT,raw_unit TEXT,conversion TEXT,source TEXT,PRIMARY KEY(code,date));
CREATE TABLE nav(code TEXT,date TEXT,nav TEXT,source TEXT,PRIMARY KEY(code,date));
CREATE TABLE nav_candidates(code TEXT,date TEXT,nav TEXT,source_type TEXT,source_url TEXT,observed_at TEXT,PRIMARY KEY(code,date,source_type));
CREATE TABLE idx(code TEXT,date TEXT,close TEXT,source TEXT,PRIMARY KEY(code,date));
CREATE INDEX shares_date ON shares(date); CREATE INDEX nav_date ON nav(date); CREATE INDEX idx_date ON idx(date);''')
    count=Counter();errors=[]
    for path in sorted((ROOT/'industry-raw').glob('sse-*.json')):
        if path.name.endswith('.meta.json'):continue
        day=path.stem[4:]
        if len(day)!=10:continue
        data=json.loads(path.read_text(encoding='utf8'))
        for row in data.get('result',[]):
            try:
                if row['STAT_DATE']!=day:raise ValueError('日期不一致')
                raw=positive(row['TOT_VOL'],True);shares=str(Decimal(raw)*10000)
                db.execute('INSERT INTO shares VALUES(?,?,?,?,?,?,?,?)',(row['SEC_CODE'],day,shares,'SSE',raw,'万份','×10000',str(path)))
                count['sse_shares']+=1
            except (ValueError,KeyError,sqlite3.IntegrityError,InvalidOperation) as e:errors.append([str(path),row.get('SEC_CODE'),str(e)])
    for row in json.loads((ROOT/'szse-shares.json').read_text(encoding='utf8')):
        try:
            raw=positive(row['shares'],True)
            db.execute('INSERT INTO shares VALUES(?,?,?,?,?,?,?,?)',(row['code'].strip(),row['date'],raw,'SZSE',raw,'份','×1',row['source']))
            count['szse_shares']+=1
        except (ValueError,KeyError,sqlite3.IntegrityError,InvalidOperation) as e:errors.append(['szse',row.get('code'),str(e)])
    for path in (ROOT/'fund-history').glob('*.json'):
        data=json.loads(path.read_text(encoding='utf8'))
        for row in data.get('nav_rows',[]):
            try:
                db.execute('INSERT INTO nav_candidates VALUES(?,?,?,?,?,?)',(data['code'],row['FSRQ'],positive(row['DWJZ']),
                           'EASTMONEY_NAV',row.get('source_url') or data['nav_sources'][0],data.get('retrieved_at')))
                count['nav_eastmoney_candidates']+=1
            except (ValueError,KeyError,sqlite3.IntegrityError,InvalidOperation) as e:errors.append([str(path),row.get('FSRQ'),str(e)])
    for path in sorted((ROOT/'official-nav'/'sse').glob('*.json')) if (ROOT/'official-nav'/'sse').exists() else []:
        data=json.loads(path.read_text(encoding='utf8'))
        for row in data['records']:
            if row.get('status')!='accepted':continue
            try:
                if row['date']!=data['as_of'] or row['source']!='SSE_PCF_PRIOR_DAY_NAV':raise ValueError('official NAV date/source mismatch')
                db.execute('INSERT INTO nav_candidates VALUES(?,?,?,?,?,?)',(row['code'],row['date'],positive(row['nav']),
                           'SSE_PCF_PRIOR_DAY_NAV',row['source_url'],row['retrieved_at_utc']))
                count['nav_sse_official_candidates']+=1
            except (ValueError,KeyError,sqlite3.IntegrityError,InvalidOperation) as e:errors.append([str(path),row.get('code'),str(e)])
    conflicts=[]
    for code,day in db.execute('SELECT code,date FROM nav_candidates GROUP BY code,date'):
        choices=db.execute('SELECT nav,source_type,source_url FROM nav_candidates WHERE code=? AND date=? ORDER BY CASE source_type WHEN "SSE_PCF_PRIOR_DAY_NAV" THEN 0 ELSE 1 END',(code,day)).fetchall()
        value,kind,url=choices[0]
        if any(abs(Decimal(value)-Decimal(other[0]))>Decimal('0.0001') for other in choices[1:]):
            conflicts.append({'code':code,'date':day,'choices':choices})
        db.execute('INSERT INTO nav VALUES(?,?,?,?)',(code,day,value,kind+'|'+url))
        count['nav']+=1
    catalog=json.loads((ROOT/'all-index-catalog.json').read_text(encoding='utf8'))
    for item in catalog['records']:
        for row in item.get('points',[]):
            try:
                day=row['tradeDate'];day=day[:4]+'-'+day[4:6]+'-'+day[6:]
                db.execute('INSERT INTO idx VALUES(?,?,?,?)',(item['code'],day,positive(row['close']),item.get('daily_sources',{}).get(day,item['source'])))
                count['index']+=1
            except (ValueError,KeyError,sqlite3.IntegrityError,InvalidOperation) as e:errors.append([item.get('code'),row.get('tradeDate'),str(e)])
    from index_price_sources import supplement
    count['supplementary_index_points']=supplement(db)
    count['index']+=count['supplementary_index_points']
    db.commit()
    count['matched_share_nav']=db.execute('SELECT COUNT(*) FROM shares s JOIN nav n ON n.code=s.code AND n.date=s.date').fetchone()[0]
    count['missing_nav_for_shares']=db.execute('SELECT COUNT(*) FROM shares s LEFT JOIN nav n ON n.code=s.code AND n.date=s.date WHERE n.code IS NULL').fetchone()[0]
    count['share_dates']=db.execute('SELECT COUNT(DISTINCT date) FROM shares').fetchone()[0]
    db.close()
    report={'counts':dict(count),'errors':errors[:100],'error_count':len(errors),
            'nav_cross_source_conflicts':conflicts[:100],'nav_conflict_count':len(conflicts),
            'note':'原单位与转换已逐行保存；官方净值优先，同代码同日去重；跨源差异保留审核；未填补缺失净值'}
    (ROOT/'history-quality.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    if errors:temp.unlink();raise ValueError(f'质量校验失败 {len(errors)} 条')
    temp.replace(out)
    print(json.dumps(report['counts'],ensure_ascii=False))
if __name__=='__main__':build()
