"""Publish source capability, permission, price and exact acquisition requirements."""
import csv,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def main():
    read=lambda p:json.loads(p.read_text(encoding='utf8'))
    plan=read(ROOT/'data-source-access-plan.json');ledger=read(ROOT/'etf-index-sector-ledger.json')
    baseline=list(csv.DictReader((ROOT/'mapping-evidence/pending-67-baseline.csv').open(encoding='utf-8-sig')))
    current={r['etf_code']:r for r in ledger['records']};resolved=[current[r['etf_code']] for r in baseline if current[r['etf_code']]['verification_status']=='verified']
    required=plan['requirements'];pending=ledger['status_counts'].get('pending',0)
    lines=['# 一年逐日历史权重：可用来源、权限和费用审核','',
        f'资料核对日期：{plan["checked_on"]}。当前待核实{pending}只；本轮原67只中补证{len(resolved)}只。数据价格是该日公开资料核验，不是供应商报价、未下单，也没有把付费文档当作已取得的数据。',
        '', '## 结论先行','',
        '本次核验的免费渠道尚不能补齐全量行业／主题ETF的一年逐日完整权重；这不等于证明世界上不存在其他免费渠道。免费发行人材料可继续核实映射和报告期持仓。当前3只新增关系来自免费官方材料，不是购买后得到。',
        '购买月度权重权限不能自动实现逐日完整历史。日度前十大、供应商重建权重、PCF篮子和指数公司每日原始完整权重分别标记，不替换、不合并冒充。',
        '', '## 逐个来源的实际能力与费用','',
        '| 来源 | 能取得什么 | 需要什么权限 | 已核验费用／报价状态 | 是否解决全量严格每日权重 | 来源 |','|---|---|---|---|---|---|']
    for r in plan['sources']:
        source=f'[文档]({r["source"]})'+(f' / [价格]({r["price_source"]})' if r.get('price_source') else '')
        lines.append(f'| {r["provider"]} | {r["granularity"]} | {r["permission"]} | {r["fee"]} | {r["fit"]}；{r["status"]} | {source} |')
    lines += ['', '### 当前可以明确核对的花费','',
        '- Tushare公开个人积分表：2000档200元／年、5000档500元／年、10000档1000元／年；机构价格按官网个人价10倍。以开通页面、数据用途和实际账户权限为准。没有推断未列出的8000积分档售价。',
        '- index_weight至少2000积分，但仍是月度。etf_basic至少5000积分，含当前ETF与指数代码关系，可优先对剩余名单取样；它没有给出历史跟踪关系有效区间。etf_index是指数目录，不是ETF逐只历史映射表，文档为8000积分。',
        '- 沪市PCF成分及最小申赎单位资料文档均要求8000积分；未取到账号样例前不保证本项目一年、全部ETF和沪深两市的实际覆盖。PCF不是ETF真实持仓，也不是指数公司原始权重。',
        '- 米筐、理杏仁、聚宽、指数公司和机构终端的本项目适用价格尚未取得可核验固定报价，全部标为需询价；不套用旧文章价格、不按0元处理。',
        '- 若已有学校／公司账号，先核实际API、下载与用途权限，可能无需新购基础订阅；现有账号的终端访问许可不能直接等同于网站公开展示许可。',
        '', '### 为什么几个看似合适的接口仍不满足','',
        '- 米筐index_weights是月度；index_weights_ex的日度值有重建成分，覆盖列表主要为部分宽基／策略指数。不能推广为数百个行业主题指数的官方原始日度数据，也未在本机取样成功。',
        '- 理杏仁官方说明：月末有所有样本权重，其他时间点只有每日前十大；未披露部分必须继续未知。',
        '- 中信日度权重只针对中信行业系列，不能替换ETF真实跟踪的中证、国证等指数，也不能直接替换申万31行业底表。',
        '- 聚宽网页工具访问受地区限制，本机没有认证账号；本轮未取得其官方实时数据样例，未把二手教程或date查询参数认定为每日全量。',
        '', '## 还需要哪些数据','',
        f'现有观察区间{required["observation_range"][0]}至{required["observation_range"][1]}。为覆盖首个五日窗口的基期，权重需求应从{required["weight_range"][0]}开始，到{required["weight_range"][1]}结束，涉及本地{required["required_date_count"]}个不同交易日，不能只买观察区间起日之后的数据。',
        f'已导出{required["verified_index_identities_in_request"]}个当前已核实、非增强基准的指数身份：[询价／覆盖核对CSV](index-data-request-inventory.csv)。它包含境外及非股票索引，需按asset_buckets分单；并非全部都应进入申万31行业。该名单与382组历史计算池、329份已采权重不是同一统计口径，也不宣称覆盖了历史全部在市ETF。尚未匹配的{pending}只另见剩余原因表。',
        '', '必须向数据方明确索取：','']
    lines += ['- '+r+'。' for r in required['other_required_datasets']]
    lines += ['', '每条权重记录至少应包含：`'+ '`, `'.join(required['mandatory_fields'])+'`。权重日、原始发布时间、抓取时间、生效区间和修订版本不得混为一个日期。历史证券身份需带交易所／ISIN，避免沪深港同码。',
        '', '## 付款／接入前的样例验收','']
    lines += ['- '+r+'。' for r in required['acceptance']]
    lines += ['', '## 还应写进询价的费用项目','']
    lines += ['- '+r+'。' for r in required['quote_items']]
    lines += ['', '只要没有取得符合上述条件的数据，本项目严格逐日PIT仍未完整就绪；已有4个报告期末回溯点保留，不能用当前权重倒填。服务器运行费与未来模型日报API费属于另外项目，不计作历史权重采购费。',
        '', '## 当前访问状态与可追溯证据','',
        '本轮检查的相关环境变量未配置可用凭据；未购买数据、未申请试用、未联系供应商，也没有将密钥写进项目。官方资料原始响应、哈希及时间见`backend/source-access-evidence/research-manifest.json`；仅HTTP200不表示可用数据，MSCI挑战页保留为访问失败证据。',
        '`backend/data-source-access-plan.json`保存结构化来源与字段需求；网页同源展示。费用仅按引用文档的核对日期描述，后续采购须重新确认。','']
    lines += ['', '## 本轮新增历史证据','', '[实际取到的历史权重归档及精确日期缺口](ARCHIVED_WEIGHT_COVERAGE.md)；[一年历史披露持仓参考曲线](DISCLOSED_INDUSTRY_HISTORY.md)。有真实历史快照不等于每个交易日完整，也不等于原始披露可见性已证实。','']
    # A compact delta table keeps mapping progress independent of weight licensing.
    lines += ['## 本轮免费补证的ETF','', '| ETF | 当前指数 | 提供方／代码 | 发行人证据 |','|---|---|---|---|']
    for r in resolved:lines.append(f'| {r["etf_code"]} {r["name"]} | {r["index_name"]} | {r["index_identity"]["matching_key"]} | [材料]({r["mapping_source"]}) |')
    (ROOT.parent/'reports/SOURCE_ACCESS_COST_AUDIT.md').write_text('\n'.join(lines),encoding='utf8')
    print({'sources':len(plan['sources']),'resolved_from_67':len(resolved),'remaining':pending,'request_dates':required['required_date_count']})

if __name__=='__main__':main()
