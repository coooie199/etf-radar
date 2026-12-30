"""Build conservative sector and cross-border views from existing audited flows."""
import json
import sqlite3
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

ROOT=Path(__file__).resolve().parent
D=Decimal

def read(name):
    return json.loads((ROOT/name).read_text(encoding='utf8'))

# These are provisional display categories, not official SW index memberships.
SECTOR_RULES=[
    ('食品饮料',('食品','饮料')),
    ('医药生物',('医药','医疗','医械','医卫')),
    ('银行',('银行',)),
    ('非银金融',('证券','券商','保险','非银')),
    ('煤炭',('煤炭',)),
    ('房地产',('地产','房地产')),
    ('电子',('电子','集成电路','半导体','芯片')),
    ('通信',('通信','电信')),
    ('农林牧渔',('农业','农林牧渔','农牧渔','畜牧','养殖')),
    ('有色金属',('有色','黄金股','黄金产业')),
    ('家用电器',('家用电器','家电')),
    ('汽车',('汽车',)),
    ('电力设备',('电力设备','光伏','电池')),
    ('计算机',('计算机','软件')),
    ('公用事业',('全指公用','绿色电力','电力指数')),
    ('交通运输',('运输指数',)),
    ('石油石化',('油气产业',)),
    ('建筑装饰',('基建工程',)),
]
# Individually reviewed CNI tracking indices with a narrow industry exposure.
# This is an editorial display mapping, not an official SW constituent mapping.
CNI_INDUSTRY_INDEX={
    '399264':'计算机','399275':'医药生物','399389':'通信',
    '399395':'有色金属','399396':'食品饮料','399433':'交通运输',
    '399437':'非银金融','399438':'公用事业','399439':'石油石化',
    '399441':'医药生物','980016':'医药生物','980017':'电子',
    '980028':'家用电器','980030':'电子',
}
SW31_LABELS=(
    '农林牧渔','基础化工','钢铁','有色金属','电子','汽车','家用电器','食品饮料',
    '纺织服饰','轻工制造','医药生物','公用事业','交通运输','房地产','商贸零售',
    '社会服务','综合','建筑材料','建筑装饰','电力设备','机械设备','国防军工',
    '计算机','传媒','通信','银行','非银金融','煤炭','石油石化','环保','美容护理')

def sector_label(group):
    if group['index_provider']=='CNI':return CNI_INDUSTRY_INDEX.get(group['index_code'])
    if group['index_provider']!='CSI' or group['index_class']!='Sector':return None
    name=group['index_name']
    matches=[label for label,terms in SECTOR_RULES if any(term in name for term in terms)]
    return matches[0] if len(matches)==1 else None

def cross_label(profile,universe_row):
    name=profile.get('tracking_name') or ''
    fund_type=profile.get('fund_type') or ''
    exchange_type=universe_row.get('exchange_type') or ''
    # Commodity gold is identified by the underlying, never by ETF name alone.
    physical=any(term in name.upper() for term in ('黄金9999','黄金现货','上海金','AU9999','AU99.99','黄金T+D'))
    if physical:return '黄金现货', '商品', 'tracking_underlying_secondary'
    if '黄金' in name and any(term in name for term in ('矿','产业','股票','股')):
        return '黄金股票', '股票', 'tracking_underlying_secondary'
    if not ('跨境' in exchange_type or '海外股票' in fund_type):return None
    if any(term in name for term in ('纳斯达克','纳指','NASDAQ')):label='纳指'
    elif any(term in name for term in ('日经','日本','TOPIX')):label='日经／日本'
    elif any(term in name for term in ('恒生','港股','香港','港通')):label='港股'
    elif any(term in name for term in ('中概','中国互联网','海外中国')):label='中概／海外中国'
    elif any(term in name for term in ('标普','美国','道琼斯','道指')):label='美国其他'
    else:label='其他跨境'
    return label,'股票', 'fund_profile_secondary'

def main():
    radar=read('rolling-radar-5d.json')
    exposure_path=ROOT/'sw-industry-exposure.json'
    sw_records={r['index_code']:r for r in json.loads(exposure_path.read_text(encoding='utf8'))['records']} if exposure_path.exists() else {}
    universe={r['code']:r for r in read('universe.json')['universe']}
    profiles={p.stem:json.loads(p.read_text(encoding='utf8')) for p in (ROOT/'profiles').glob('*.json')}
    cross={}
    for code,row in universe.items():
        profile=profiles.get(code)
        if not profile:continue
        label=cross_label(profile,row)
        if label:
            cross[code]={'code':code,'name':profile.get('name') or row['name'],
                         'label':label[0],'asset_class':label[1],'classification_basis':label[2],
                         'tracking_name':profile.get('tracking_name'),'source':profile.get('source'),
                         'observed_at':profile.get('observed_at'),'exchange':row['exchange']}
    db=sqlite3.connect(ROOT/'history.sqlite')
    shares=defaultdict(dict);nav=defaultdict(dict)
    for code,day,value in db.execute('SELECT code,date,shares FROM shares'):
        if code in cross:shares[code][day]=D(value)
    for code,day,value in db.execute('SELECT code,date,nav FROM nav'):
        if code in cross:nav[code][day]=D(value)
    db.close()
    from event_rules import split_factors
    factors=split_factors()
    from event_rules import pending_split_dates
    from fund_status import inactive_dates
    inactive=inactive_dates()
    unverified={(r['code'],r['effective_date']) for r in read('corporate-actions.json')['records']
                if r.get('event_type')=='share_conversion' and (r['code'],r['effective_date']) not in factors}
    jump_path=ROOT/'share-nav-jump-candidates.json'
    if jump_path.exists():
        unverified.update((r['code'],r['effective_date']) for r in json.loads(jump_path.read_text(encoding='utf8'))['candidates'])
    unverified.update(pending_split_dates())
    snapshots=[]
    for source in radar['snapshots']:
        sector=defaultdict(lambda:{'flow_cny':0.0,'baseline_aum_cny':0.0,'end_aum_cny':0.0,
                                    'index_codes':[],'etf_codes':[],'weighted_return_numerator':0.0})
        for group in source['groups']:
            sw=sw_records.get(group['index_code'])
            label=sw['dominant_sector'] if sw and source['as_of']==radar['snapshots'][-1]['as_of'] and all(d<=source['as_of'] for d in sw['weight_dates']) else None
            if not label or not group['complete']:continue
            bucket=sector[label]
            bucket['flow_cny']+=group['net_flow_cny']
            bucket['baseline_aum_cny']+=group['baseline_aum_cny']
            bucket['end_aum_cny']+=group['end_aum_cny']
            bucket['weighted_return_numerator']+=group['index_return_pct']*group['baseline_aum_cny']
            bucket['index_codes'].append(group['index_code'])
            bucket['etf_codes'].extend(group['member_codes'])
        sector_rows=[]
        for label,b in sorted(sector.items()):
            if label not in SW31_LABELS:raise ValueError(f'unknown SW31 display label: {label}')
            base=b.pop('baseline_aum_cny');weighted=b.pop('weighted_return_numerator')
            b['baseline_aum_cny']=base
            b['flow_ratio_pct']=b['flow_cny']/base*100 if base else None
            b['weighted_index_return_pct']=weighted/base if base else None
            sector_rows.append({'label':label,**b})
        cross_rows=[];cross_missing=[]
        days=source['dates'];baseline=days[0]
        for code,meta in sorted(cross.items()):
            if source['as_of']>=inactive.get(code,'9999-12-31'):continue
            if code not in shares or min(shares[code])>baseline:continue
            no_shares=[day for day in days if day not in shares[code]]
            no_nav=[day for day in days if day not in nav[code]]
            no_split=[day for day in days[1:] if (code,day) in unverified]
            if no_shares or no_nav or no_split:
                cross_missing.append({'code':code,'missing_shares':no_shares,'missing_nav':no_nav,
                                      'unverified_split':no_split,
                                      'latest_nav_date':max((d for d in nav[code] if d<=days[-1]),default=None)})
                continue
            base=shares[code][baseline]*nav[code][baseline]
            if base<=0:continue
            amount=sum(((shares[code][day]-shares[code][prev]*factors.get((code,day),D(1)))*nav[code][day]
                        for prev,day in zip(days,days[1:])),D(0))
            end=shares[code][days[-1]]*nav[code][days[-1]]
            cross_rows.append({'code':code,'label':meta['label'],'asset_class':meta['asset_class'],
                               'flow_cny':float(amount),'baseline_aum_cny':float(base),
                               'end_aum_cny':float(end),'flow_ratio_pct':float(amount/base*100)})
        snapshots.append({'as_of':source['as_of'],'sector_rows':sector_rows,
                          'crossborder_active_codes':[code for code in cross if source['as_of'] in shares[code] and source['as_of']<inactive.get(code,'9999-12-31')],
                          'crossborder_rows':cross_rows,'crossborder_missing':cross_missing})
    output={'schema_version':1,'status':'provisional_classification',
            'sector_display_basis':'Legacy tag rows retained for audit compatibility only. Primary industry display uses weighted-industry-exposure.json without dominance thresholds.',
            'sector_rows_are_legacy_tags':True,
            'index_sector_labels':{code:r['dominant_sector'] for code,r in sw_records.items() if r['dominant_sector']},
            'sector_taxonomy':SW31_LABELS,
            'sector_taxonomy_source':'https://wxweb.swsresearch.com/swsreport/2021_08/328340.pdf',
            'classification_note':'Sector labels use selected CSI Sector indices and an explicit whitelist of reviewed CNI industry indices. They are provisional display categories, not formal SW31 constituent mapping. Cross-border and gold labels use secondary fund profile tracking underlying; fund names alone are insufficient.',
            'crossborder_meta':cross,'snapshots':snapshots}
    payload=json.dumps(output,ensure_ascii=False,separators=(',',':'))
    (ROOT/'sector-crossborder-5d.json').write_text(payload,encoding='utf8')
    (ROOT.parent/'data'/'generated'/'sector-crossborder-5d.js').write_text('window.SECTOR_CROSSBORDER='+payload+';',encoding='utf8')
    latest=snapshots[-1]
    print(json.dumps({'date':latest['as_of'],'sector_categories':len(latest['sector_rows']),
                      'crossborder_universe':len(cross),'crossborder_calculable':len(latest['crossborder_rows']),
                      'crossborder_missing':len(latest['crossborder_missing'])},ensure_ascii=False))

if __name__=='__main__':main()
