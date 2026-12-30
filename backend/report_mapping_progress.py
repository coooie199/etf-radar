"""Publish current mapping coverage, unresolved ETFs and industry evidence boundaries."""
import csv,json
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def main():
    read=lambda name:json.loads((ROOT/name).read_text(encoding='utf8'))
    ledger=read('etf-index-sector-ledger.json');rows=ledger['records']
    exposure=read('sw-industry-exposure.json')
    sectors=sorted(set(r['sector'] for r in read('industry-exposure/stock-sw31.json')['stocks'].values()))
    dominant=Counter(r['dominant_sector'] for r in exposure['records'] if r['dominant_sector'])
    missing=[s for s in sectors if s not in dominant]
    pending=[r for r in rows if r['verification_status'] in ('pending','unmatched')]
    out=ROOT.parent/'reports';out.mkdir(exist_ok=True)
    fields=['etf_code','name','fund_type','index_code','index_name','verification_status','mapping_source','relation_note']
    with (out/'mapping-pending.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(pending)
    benchmarks=sum(r['relation_type']=='enhanced_benchmark' for r in rows)
    cni=read('official-cni-product-mappings.json')
    queue=read('mapping-queue-audit.json') if (ROOT/'mapping-queue-audit.json').exists() else None
    hsi=read('official-hsi-relationships.json') if (ROOT/'official-hsi-relationships.json').exists() else {'records':[]}
    nasdaq=read('official-nasdaq-relationships.json') if (ROOT/'official-nasdaq-relationships.json').exists() else {'records':[]}
    extra=read('additional-provider-relationships.json') if (ROOT/'additional-provider-relationships.json').exists() else {'records':[]}
    weighted=read('weighted-industry-exposure.json') if (ROOT/'weighted-industry-exposure.json').exists() else None
    lines=['# ETF指数及行业映射进展审核','',
        f'当前ETF台账：{ledger["count"]}只。关系状态：'+ '；'.join(f'{k}={v}' for k,v in ledger['status_counts'].items())+'。',
        f'已核实关系包含{benchmarks}只增强ETF的业绩比较基准；这些不是被动跟踪关系，不因补充基准而自动并入被动指数组计算。',
        '', '## 累计补证过程（含前轮）', '',
        '- 前轮起点：已核实1367、待核实351、不适用45，共1763只；前轮结束时已核实1486、待核实232。以下232只专项统计对应本轮增量。',
        f'- 国证官方产品关联接口按指数代码检索，归档原始响应、来源URL及观测时间；最新批次检索{len(cni["requested_indices"]) if isinstance(cni["requested_indices"],list) else cni["requested_indices"]}个指数组，确认{len(cni["records"])}条ETF关系，请求错误{len(cni["errors"])}个，多指数冲突{len(cni["conflicts"])}个。',
        '- 前轮68条已有候选获得官方关系证明，另新增159918→399624、158109→399667两条关系；本轮扩展检索又确认39只ETF关系。新增关系的历史有效期尚未审定，未据此倒填整年被动资金计算。',
        '- 中证归档产品表中另有49只增强ETF；按精确基金代码核实基准，单独标注，不把基准行业当成实际持仓行业。',
        '- 官方产品关系证明当前关联，不证明此前每个交易日的关联；行业权重证据与跟踪关系证据分开记录。',
        '', '## 原232只待核实ETF的专项复核','',
        f'恒生官方目录与发行人文件双重核实{len(hsi["records"])}只；纳斯达克100官方说明书与发行人文件双重核实{len(nasdaq["records"])}只。官方代号保留各自提供方命名空间，不能把HSI、NASDAQ代号当作中证／国证代码。',
        f'后续追加提供方资料与发行人交叉核实{len(extra["records"])}只，详见 [本轮历史权重及映射补证](HISTORICAL_WEIGHT_PROGRESS.md)。其中标普文件明确标记可信镜像，未冒充官方域名下载。',
        '这些新关系展示在网页映射表；尚未完成历史生效期、币种／收益变体和行情序列匹配，不自动扩大历史四象限计算池。名称只用于挑选待查接口，国证关系仍须在官方产品表精确命中ETF代码。',
        *( [f'以原232只为固定复核队列，截至{queue["as_of"]}，已确认{queue["status_counts"].get("verified",0)}只、仍待核实{queue["status_counts"].get("pending",0)}只；{queue["latest_shares_available"]}只均有最新份额记录。逐只状态、最近份额日及净值日见 [mapping-232-review.csv](mapping-232-review.csv)。',
             '最新份额披露不证明当日可交易，也不能排除临时停牌；但不能将查不到指数映射直接归因于停牌。交易停牌、暂停申赎、退市、净值披露滞后与映射证据不足分别处理。现有公告标题仅作复核导航，没有据标题自动断言现时停牌。',
             '剩余证据分组：'+ '；'.join(f'{dict(bond_index_provider_evidence_pending="债券指数",domestic_provider_or_issuer_evidence_pending="境内股票指数",offshore_provider_or_issuer_evidence_pending="跨境指数",commodity_target_identity_pending_not_sw_industry="商品实际标的").get(k,k)} {v}只' for k,v in queue['reasons'].items() if not k.startswith('resolved'))+'。'] if queue else []),
        '本轮S&P官方方法文件请求返回HTTP403，未使用猜测代号补入；MSCI、富时、债券指数及商品实际标的继续按提供方、发行人文件分队列补证。商品不是申万股票行业，不能为提高行业覆盖率硬归类。',
        '', '## 31行业敞口与旧标签规则的区别', '',
        '当前31行业主展示已改为按成分权重拆分，无60%／90%筛选。下面保留前版标签统计及原7个例子作为变更说明，不代表行业数据缺失。当前金额与未知项见 [权重穿透方法](WEIGHTED_INDUSTRY_METHOD.md)。',
        f'已取得{len(exposure["records"])}个指数的官方权重联查结果；当前主展示按成分权重拆分，{sum(r["flow_cny"] is not None for r in weighted["sector_rows"]) if weighted else "待计算"}/31个行业在已覆盖样本中有贡献。旧版单归属标签不能用于衡量行业数据完整性。',
        '下列是被旧单归属规则排除的7个标签，不是当前行业资金缺口；它们现按真实权重参与主展示。',
        '', '| 旧标签未归属的行业 | 已采指数中该行业最大权重 | 指数 |','|---|---:|---|']
    for sector in missing:
        best=max(exposure['records'],key=lambda r:r['sector_weights_pct'].get(sector,0))
        lines.append(f'| {sector} | {best["sector_weights_pct"].get(sector,0):.3f}% | {best["index_code"]} {best["index_name"]} |')
    lines+=['', '### 环保候选的官方产品类型核对','',
            '本轮另查中证环境治理399806与中证水环境治理930854的官方关联产品表：399806列出501030、164908，类型均为LOF；930854返回空产品表。它们不能当作本项目ETF载体加入。此结论仅针对这两个已查候选，不等于断言全市场不存在其他环保ETF。',
            '中证环保000827是环保产业链主题，当前申万环保权重仅4.669%，不能按指数名称硬归入申万环保；旅游与家居家电也保留跨行业性质，不能把不足60%的单一行业敞口放大到100%。',
            '核对原始响应：`backend/mapping-evidence/seven-sector-products/399806.json`、`930854.json`；[中证环境治理编制方案](https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/indices/detail/files/zh_CN/20231208175357-399806_Index_Methodology_cn.pdf)。']
    lines+=['','当前主要方法是按权重拆分的行业资金敞口：未知权重保留，不归一化；当前权重快照不能冒充一年历史权重。申万股票历史生效区间已取得，但历史指数权重、ETF跟踪变更有效期及原始披露时点仍须核实。',
        '', '## 剩余逐只复核队列','',f'待核实或未匹配共{len(pending)}只，完整清单见 [mapping-pending.csv](mapping-pending.csv)，含当前跟踪名称、代码、基金类型及来源；没有用名称猜测正式指数代码。',
        '', '## 来源与复现','',
        '[国证官方产品关联接口](https://www.cnindex.com.cn/info/fund?indexCode=399624&pageNum=1&rows=2000)；中证官方产品表原始响应位于 `backend/industry-raw/products-*.json`。',
        '`backend/mapping-evidence/cni-products/` 保存国证原始响应；`official-cni-product-mappings.json`、`enhanced-benchmark-mappings.json` 保存结构化结果；`etf-index-sector-ledger.json` 与网页台账同源。',
        '恒生原始目录及其哈希、发行人文件ID和文本哈希保存于 `backend/official-hsi-relationships.json`；纳斯达克对应 `official-nasdaq-relationships.json`，原始PDF保留在 `mapping-evidence/`，目录更新保留版本和抓取结果。',
        '每日更新已加入国证官方关联核对、外部官方目录刷新、增强ETF基准重建、恒生／纳指关系重建及本报告生成。接口异常保留错误记录，不将缺失补零；尚未完成的十日07:30生产验收没有因本轮映射改善而变更。','']
    (out/'MAPPING_PROGRESS_AUDIT.md').write_text('\n'.join(lines),encoding='utf8')
    print(json.dumps({'statuses':ledger['status_counts'],'enhanced_benchmarks':benchmarks,'weighted_industry_contributions':sum(r['flow_cny'] is not None for r in weighted['sector_rows']) if weighted else None,'legacy_tag_examples':missing},ensure_ascii=False))

if __name__=='__main__':main()
