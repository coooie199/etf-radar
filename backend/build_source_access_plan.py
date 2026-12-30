"""Materialize verified source capabilities and a vendor-ready data request.

Price facts are a dated documentation check, not a live quote or purchase.
Re-run only after checking the cited sources; no paid API is invoked here.
"""
import csv,json
from collections import defaultdict
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def main():
    read=lambda n:json.loads((ROOT/n).read_text(encoding='utf8'))
    evidence=read('source-access-evidence/research-manifest.json')
    checked=evidence[0]['checked_at'][:10]
    rows=[
      dict(id='public_reports',provider='基金公司／交易所公开报告',granularity='季末前十大；年末／半年末完整股票表',permission='公开文件，无本机订阅',fee='数据订阅费0；采集运行成本另计',annual_cny=0,
           status=f'已取得{len(read("historical-report-industry.json")["holdings_records"])}份报告，非逐日权重',fit='不能补齐每日全量',source='https://fundf10.eastmoney.com/',kind='periodic_disclosure'),
      dict(id='public_index',provider='中证／国证公开权重',granularity='当前快照；历史日期请求实测不匹配',permission='公开下载；公开展示授权另核',fee='本次公开获取未发生订阅费',annual_cny=0,
           status='保留日期不符响应，不按历史入库',fit='本次未找到免费全年逐日全量',source='https://www.cnindex.com.cn/zh_services/index_agent/index.html?act_menu=4&act_service=4',kind='current_snapshot'),
      dict(id='tushare_monthly',provider='Tushare index_weight',granularity='月度全成分权重',permission='Token＋至少2000积分',fee='公开个人2000积分档200元/年；机构按官网个人价10倍；实际开通核验',annual_cny=200,
           status='文档已核；无Token，未取付费数据',fit='付费后仍不能直接成为逐日全量',source='https://tushare.pro/document/2?doc_id=96',price_source='https://tushare.pro/document/2?doc_id=290',kind='monthly_weights'),
      dict(id='tushare_mapping_pcf',provider='Tushare etf_index／沪市PCF',granularity='基准目录；每日申赎篮子及现金差额',permission='各接口文档要求8000积分；沪深权限与历史覆盖分别核验',fee='8000档未单列报价；公开10000积分档1000元/年仅作参考，不推断800元档',annual_cny=None,
           status='文档已核；无Token，未实测一年数据',fit='有助映射或篮子敞口；不是每日指数真实权重',source='https://tushare.pro/document/2?doc_id=386',extra_sources=['https://tushare.pro/document/2?doc_id=471','https://tushare.pro/document/2?doc_id=535'],kind='pcf_not_holdings'),
      dict(id='tushare_citic',provider='Tushare ci_index_weight_d',granularity='中信行业日度成分权重',permission='Token＋10000积分',fee='公开个人10000积分档1000元/年；机构价另核',annual_cny=1000,
           status='文档已核；无Token，未实测',fit='仅中信行业，不能替换ETF真实跟踪的中证／国证指数',source='https://tushare.pro/document/2?doc_id=518',kind='different_index_family'),
      dict(id='rq_monthly',provider='RQData index_weights',granularity='月度更新的历史权重',permission='RQData授权账号／License；按指数权限验收',fee='官网引导试用／询价；未取得适用套餐的固定报价',annual_cny=None,
           status='官方文档已核，未连接数据API',fit='date参数不代表每日原始权重',source='https://rqopen.ricequant.com/doc/rqdata/python/indices-mod',price_source='https://www.ricequant.com/welcome/store/',kind='monthly_weights'),
      dict(id='rq_daily',provider='RQData index_weights_ex',granularity='有限指数的历史日度重建权重',permission='RQData授权；需样例和实际指数白名单',fee='需询价；试用资格、期限及接口权限以开通结果为准',annual_cny=None,
           status='文档说明依据历史月末成分及PCF重建；非已取得数据',fit='不是全行业主题覆盖，也非发布方每日原始权重',source='https://rqopen.ricequant.com/doc/rqdata/python/indices-mod',price_source='https://www.ricequant.com/welcome/trial/rq-sdk',kind='vendor_reconstructed'),
      dict(id='lixinger',provider='理杏仁 constituent-weightings',granularity='月末全成分；其他日期仅前十大',permission='专属Token及对应API权限',fee='未查得此接口可核验的固定公开价格，需账户报价',annual_cny=None,
           status='官方接口文档已核；无Token，未取样',fit='可补部分每日敞口，但不能冒充每日全量',source='https://www.lixinger.com/api/open-api/html-doc/cn/index/constituent-weightings',kind='daily_top10_monthend_full'),
      dict(id='joinquant',provider='JQData／聚宽',granularity='成分、权重日期粒度须以官方返回样例确认',permission='账号、SDK权限及可访问的网络地区',fee='未获得适用权限的当前官方报价，需询价',annual_cny=None,
           status='网页工具访问受地区限制；本机无认证，不绕过限制',fit='不能由查询date字段推断每日全量',source='https://www.joinquant.com/help/api/help?name=JQData',kind='not_sampled'),
      dict(id='owner_license',provider='指数公司／授权数据商',granularity='需明确订购：指定指数、一年逐日完整成分及权重',permission='对应指数数据许可、历史版本及展示／衍生使用权限',fee='按指数名单、频率、用途和交付方式询价；未获得报价',annual_cny=None,
           status='未订购；覆盖与发布日期可见性待样例核验',fit='可能满足，须先验收，不能视为保证',source='https://www.cnindex.com.cn/zh_services/index_agent/index.html?act_menu=4&act_service=4',extra_sources=['https://www.msci.com/documents/10199/248121/MSCI_Constituent_History.pdf/a83e75a6-488b-4510-be08-e776dce8b8e7'],kind='quote_required'),
      dict(id='terminal_vendor',provider='已有Wind／Choice等机构数据服务',granularity='按具体数据表、指数名单和版本查询',permission='终端许可不等于本机API／导出／网站展示权限',fee='未查得适用产品的公开固定价；若已有单位许可需核增项费用',annual_cny=None,
           status='仅核官方服务介绍；本机未认证、未取样',fit='必须证明是所需每日权重，不能只交成分名单',source='https://wind.com.cn/portal/zh/Home/index.html',extra_sources=['https://quantapi.eastmoney.com/Cmd/ShowPromotionpage?from=web'],kind='quote_required')]
    rows.insert(3,dict(id='tushare_etf_basic',provider='Tushare etf_basic 当前ETF映射',granularity='ETF代码→基准指数代码及名称、上市状态',
        permission='Token＋至少5000积分；8000积分提高频次',fee='公开个人5000积分档500元/年；若已有权限先试样例',annual_cny=500,
        status='官方字段已核；无Token，尚未验证剩余ETF覆盖',fit='有助当前映射；不提供全年跟踪有效区间或逐日权重',
        source='https://tushare.pro/document/2?doc_id=385',price_source='https://tushare.pro/document/2?doc_id=290',kind='current_etf_mapping'))
    rows.append(dict(id='ftshare_archive',provider='FTShare公开历史权重归档',granularity='已取部分月末／调样日；不是逐日全量',
        permission='本轮公开gateway接口无需Token；有访问限流，长期配额及公开展示授权待核',
        fee='本次未付费；长期使用方案及费用未核',annual_cny=None,
        status='已实际取得历史快照；原发布方链路与原始发布时间未完备',fit='可补真实历史日期证据，不能替代完整每日PIT',
        source='https://github.com/FTShare-Lab/FTShare-skill/blob/main/ftshare-market-data/sub-skills/index-weight-summary/SKILL.md',kind='third_party_historical_archive'))
    for row in rows:row['fact_checked_on']=checked;row['full_daily_weight_data_downloaded']=False
    row_by={r['id']:r for r in rows}
    row_by['public_reports']['full_daily_weight_data_downloaded']=False
    credentials={k:False for k in ('TUSHARE_TOKEN','RQDATAC_LICENSE','JQDATA_USERNAME','LIXINGER_TOKEN')}
    # Availability is recorded as booleans; secret values never enter artifacts.
    import os
    credentials={k:bool(os.environ.get(k)) for k in credentials}
    radar=read('rolling-radar-5d.json')['snapshots'];dates=sorted({d for s in radar for d in s['dates']})
    ledger=read('etf-index-sector-ledger.json');groups=defaultdict(list)
    for r in ledger['records']:
        if r['verification_status']=='verified' and r['index_code'] and r['relation_type']!='enhanced_benchmark':
            groups[((r['index_identity'] or {})['provider'],r['index_code'])].append(r)
    inventory=[]
    for (provider,code),members in sorted(groups.items()):
        names=sorted({r['index_name'] for r in members});asset=sorted({r.get('asset_bucket') or 'unclassified' for r in members})
        inventory.append(dict(provider=provider,index_code=code,index_name=' / '.join(names),asset_buckets=' / '.join(asset),
            etf_count=len(members),etf_codes=','.join(sorted(r['etf_code'] for r in members)),
            weight_start=dates[0],weight_end=dates[-1],required_frequency='daily_full_constituents',
            currency_return_variant='must_match_issuer_before_price_join',note='当前补采名单，不冒充历史在市全量；境外／非股票单列，增强基准不作为实际持仓'))
    reports=ROOT.parent/'reports'
    with (reports/'index-data-request-inventory.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(inventory[0]));writer.writeheader();writer.writerows(inventory)
    requirement={'weight_range':[dates[0],dates[-1]],'observation_range':[radar[0]['as_of'],radar[-1]['as_of']],
        'required_trading_dates':dates,'required_date_count':len(dates),'verified_index_identities_in_request':len(inventory),
        'mandatory_fields':['provider','index_code','security_id','security_exchange_or_isin','weight_date','weight_value','weight_unit',
          'full_constituent_snapshot','snapshot_member_count','weight_kind_official_or_reconstructed','published_at','retrieved_at',
          'effective_from','effective_to','revision_id','superseded_at','source_reference'],
        'other_required_datasets':['ETF跟踪关系有效区间（不能只给当前关系）','股票行业有效区间与历史证券身份／更名记录',
          '指数调样及临时调整生效日期','ETF上市、终止上市、转换和折算记录','日终份额、单位净值、分红与修订；延迟披露时间戳'],
        'acceptance':['完整日期覆盖含首窗基期；不接受以最近月末或当前日期冒充请求日期',
          '成分数量与完整快照标记可核对；缺项留缺，不把前十大扩成100%',
          '权重单位明确；股票身份带市场，不把沪深港同码证券合并',
          '经济日、原始披露日、抓取日及修订版本分开；缺发布时间不能宣称严格PIT',
          '重建权重与官方原始权重分开，样例不满足不入严格通道',
          '先抽10个指数跨调样、公司行动、跨市场和缺口日期复核，再决定购买和接入'],
        'quote_items':['覆盖哪些指数及币种／收益版本','一年历史包与每日增量各多少钱','个人／机构API与导出权限',
          '调用量、并发、补历史费用与续费','公开网站及聚合衍生结果展示许可','发布时效、修订和缺口补数服务'],
        'purchase_authorized':False,'tokens_in_artifact':False}
    out={'checked_on':checked,'sources':rows,'credential_presence_only':credentials,'requirements':requirement,
         'finding':'No verified free channel currently satisfies full-universe one-year daily official weights; paid documentation is not data acceptance.',
         'not_a_quote':True,'purchases_made':False}
    (ROOT/'data-source-access-plan.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    (ROOT.parent/'data/generated/data-source-access-plan.js').write_text('window.DATA_SOURCE_ACCESS_PLAN='+json.dumps(out,ensure_ascii=False,separators=(',',':'))+';',encoding='utf8')
    print({'sources':len(rows),'index_request_identities':len(inventory),'required_dates':len(dates),'date_range':requirement['weight_range']})

if __name__=='__main__':main()
