"""Document the weighted proxy, source boundaries and reconciliation."""
import csv,json
from decimal import Decimal
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def main():
    read=lambda name:json.loads((ROOT/name).read_text(encoding='utf8'))
    x=read('weighted-industry-exposure.json');weights=read('sw-industry-exposure.json')
    out=ROOT.parent/'reports';out.mkdir(exist_ok=True)
    rows=x['sector_rows']+[x['unknown_classification'],x['missing_weight_files'],x['weight_rounding'],x['input_total']]
    fields=['label','flow_cny','baseline_aum_cny','end_aum_cny','flow_ratio_pct','etf_count','index_count','status']
    with (out/'industry-weighted-exposure.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    yi=lambda n:'未观察到贡献' if n is None else f'{Decimal(n)/Decimal(100000000):+.6f}'
    dates=sorted({d for r in x['index_details'] if r['status']=='weighted' for d in r['weight_dates']})
    lines=['# 31行业ETF净申赎敞口：权重穿透方法与审核','',
        '本报告取代此前把60%／90%单归属规则作为行业展示门槛的口径。旧版报告保留作变更记录，不再代表当前主展示。',
        '', '## 采用什么方法，哪些仍是项目估算','',
        '行业敞口按底层持仓权重汇总，是常见的组合穿透分析思路。Morningstar的ETF组合数据说明分别披露行业敞口和未分类部分；iShares公开持仓提供证券行业、市场价值和权重。这些来源支持持仓权重分析思路，不是对本项目资金流算法的官方背书。',
        '- [Morningstar：ETF组合与未分类数据定义](https://admainnew.morningstar.com/WebHelp/glossary_definitions/indexes/etfportfolio.htm)',
        '- [iShares：公开持仓及权重示例](https://www.ishares.com/us/products/239600/ishares-msci-acwi-etf-acwi)',
        '本项目尚无每日完整ETF真实持仓，因此以官方跟踪指数成分权重代理ETF持仓。将ETF净申赎按这些权重拆分，是资金敞口估算，不能称为行业股票实际净买入，也不存在已查证的统一官方“ETF行业资金流标准”。申万31行业是本项目选择的行业分类体系，境外、商品、债券、货币不硬塞进该体系。',
        '', '## 公式与范围','',
        '单只ETF每日净申赎＝（当日份额－前日份额×已核实折算倍数）×同日单位净值。先逐只计算，再按真实跟踪指数汇总金额。',
        '指数行业权重＝该指数中已确认属于此申万行业的股票权重之和。',
        '行业净申赎敞口＝Σ（指数组五日净申赎×该指数行业权重）。行业基期规模敞口使用同一组ETF和同一组权重计算；敞口流入率＝行业净申赎敞口÷行业基期规模敞口。它是估计比例，不是行业股票交易流入率。',
        '默认包含已覆盖的境内股票ETF，包括宽基、行业和主题；不通过60%最大行业或90%识别比例筛选。一个ETF可以对多个行业贡献，但每一元金额只按各自权重分配一次，不能把ETF只数跨行业相加。',
        '只需要份额和同日净值即可计算资金敞口，指数价格缺失不会阻断这部分金额计算；原有指数四象限仍必须有指数行情，二者不能混为一谈。',
        '', '## 未知与尾差','',
        '- 成分行业未知／非申万资产：保留实际未识别权重，不将已知部分归一化到100%。',
        '- 指数权重未取得／日期不可用：已可计算的ETF净申赎整笔单列，不能分配给任意行业。',
        '- 权重文件尾差：官方公布权重因四舍五入不一定恰好等于100%，尾差可以正或负，单独保留。',
        '- ETF份额、净值或折算输入未齐：金额本身未知，只列代码与原因，不估算金额、不补零。',
        '', '## 当前计算结果','',
        f'观察日{x["as_of"]}，五日基期{x["baseline_date"]}；使用权重经济日期：{"、".join(dates)}。这是日期明确的快照代理估算，不是每日历史权重回放。',
        f'可计算样本{x["input_total"]["etf_count"]}只ETF；{sum(r["status"]=="weighted" for r in x["index_details"])}个指数组可穿透；{sum(r["flow_cny"] is not None for r in x["sector_rows"])}/31个行业在已覆盖样本中有权重贡献。这不等于全市场ETF覆盖完整。',
        '', '| 行业／核对项目 | 五日净申赎敞口（亿元） | ETF数 | 指数组数 |','|---|---:|---:|---:|']
    lines += [f'| {r["label"]} | {yi(r["flow_cny"])} | {r["etf_count"]} | {r["index_count"]} |' for r in rows]
    lines += ['',f'行业合计＋成分未知＋未取得权重＋尾差与样本总额的守恒差为{x["conservation_error_cny"]}元。另有{len(x["missing_etf_inputs"])}条ETF成员输入未齐，具体代码与原因保存在JSON中。',
        '', '## 项目规则与数据限制','',
        '已取消60%／90%作为主展示、行业贡献和行业筛选的条件；逐指数表只描述最大行业及其实际权重，不用它替代完整行业分布。旧JSON中的dominant_sector仅作为前版审计记录，不参与当前主展示。',
        '权重必须不晚于观察日；尚未归档的历史权重不以当前快照回填。指数成员名称与股票代码共同匹配，股票行业取权重日期对应的申万有效区间。代码／名称无法确认、境外同码证券和非申万资产保留未知。',
        '权重来源存在采集错误和覆盖缺口，ETF跟踪关系的全年有效期仍未全量审定；ETF现金、衍生品、抽样复制和跟踪偏离可能导致实际持仓与指数不一致。这些限制不会通过一个人为百分比阈值消失。',
        '原来“24/31达到单归属门槛”只是旧版标签统计，不是行业数据完整性指标。原7个行业应展示按真实权重得到的部分敞口，不能标成行业资金缺失。',
        '', '## 复现文件','',
        '[下载当前行业与未知项CSV](industry-weighted-exposure.csv)；`backend/build_weighted_industry.py`为计算脚本，`backend/weighted-industry-exposure.json`含逐指数金额、权重、日期及缺口。底层官方权重和申万有效区间原始证据继续保留。','']
    verification=ROOT/'weighted-industry-verification.json'
    if verification.exists():
        checked=json.loads(verification.read_text(encoding='utf8'))
        if checked.get('as_of')==x['as_of']:
            lines+=['## 独立复核','',
                f'原始SQLite份额、同日净值与已核实折算倍数独立抽查{len(checked["raw_db_sample_indices"])}个指数组，最大金额误差{checked["max_sample_cash_error_cny"]}元；全部{checked["all_weighted_indices_rechecked"]}组再次分解复核，问题{checked["issues"]}项。',
                f'当前计算确实包括{checked["below_60pct_largest_sector_included"]}个最大行业不足60%的指数组、{checked["below_90pct_classified_weight_included"]}个已识别权重不足90%的指数组；{checked["indices_included_without_price_endpoints"]}组即使缺指数价格端点仍可按份额净值计算敞口。',
                '复核不等于已证明全部上游数据真实，也不等于历史跟踪有效期已全量审定。详情见 `backend/weighted-industry-verification.json`。','']
    text='\n'.join(lines)
    (out/'WEIGHTED_INDUSTRY_METHOD.md').write_text(text,encoding='utf8')
    (out/'SW_INDUSTRY_EXPOSURE_AUDIT.md').write_text(text,encoding='utf8')
    print({'industry_rows':len(x['sector_rows']),'reconciliation_cny':x['conservation_error_cny']})

if __name__=='__main__':main()
