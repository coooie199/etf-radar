# 历史数据补采及部署准备：2026-12-29

历史数据补采日期2026-12-29；市场观察数据仍截至2026-12-28，最近可算日2026-12-28。补采不是最新行情自动更新，不修改行情日期。

## 重点变化

| 项目 | 此前 | 当前 |
|---|---:|---:|
| 最近可算窗口ETF数 | 223 | 1248 |
| 一年首窗ETF数 | 212 | 966 |
| 有历史权重快照的指数 | 245 | 323 |
| 历史权重快照 | 2805 | 3558 |
| 权重请求接口错误 | 80 | 0 |

## ETF历史持仓

候选范围扩大至1480只ETF；计划6818份报告，接受6370份、1252只ETF、520176条股票行。
最近可算日，样本基期规模覆盖参考池93.36%，实际已穿透到行业的规模占参考池38.93%；不能把规模覆盖率当作行业识别完整率。
448份报告只有港股代码持仓，不强归申万；0份格式或质量尚未核定，保留隔离；133项采集目录／目标报告问题按原样留缺，不认定它们停牌或退市。本轮不继续逐个攻克这些边缘格式。
选取资金日之前已披露的历史报告作代理，按股票历史行业有效区间穿透，未披露部分和不能识别的证券保留未知。未用当前持仓／权重倒填；报告之间冻结权重仍是代理估算，不是每日真实持仓或严格PIT。

## 历史指数权重续采

公开归档共请求330个指数，取得目标区间快照的有323个，接口错误0项；另外7个请求没有合格窗口内快照，不能和限流混为一谈。相对本轮基线新增78个有快照的指数。
相对本轮基线新增753份真实经济日期快照。月末／调样日文件不延填到中间日期；原始发布时间缺失仍不计严格PIT。未覆盖指数及理由见[归档覆盖审核](ARCHIVED_WEIGHT_COVERAGE.md)，接口错误队列见[industry-weight-retry-remaining.csv](industry-weight-retry-remaining.csv)。

## 行业行情补数

申万官方历史行情缺项，改用官方指数分析日报按同一指数代码、同一经济日期补齐203条。已有重叠记录先逐项核对，冲突不覆盖。原响应、哈希及来源保留于backend/industry-prices/daily-analysis/。
当前31行业共7843条价格记录，仍缺31条，集中于2026-10-15。两个官方接口均未给出该日记录，不能据此断定休市或停牌，不以相邻日期价格代替。资金计算不依赖这列行情。

## 本地部署包

dist/仅包含网页、生成数据和公开审核报告，原SQLite、PDF及采集证据仍保留本地。大数据脚本按观察日分片，单文件预算20 MiB，以适配GitHub网页25 MiB上传限制；分片不等于压缩，首次加载总量仍较大。
提供手动触发的Pages工作流模板及README，尚未创建仓库、上传或发布。Pages只托管静态文件，不会自动运行现有本机采集流程；未来云端日更仍需另行配置数据持久化及失败补数。
[GitHub文件限制](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github)；[Pages限制](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)；[官方工作流说明](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)。

## 验证

- disclosed-industry-verification.json：`{"windows_checked": 249, "fund_windows_checked": 269389, "daily_cash_error_cny": "0", "prior_publication_only": true, "no_current_weight_backfill": true, "unknown_not_normalized": true, "strict_daily_pit_completed": 0, "issues": 0}`
- industry-drilldown-verification.json：`{"windows": 249, "unique_fund_windows": 269389, "sector_edges": 2181222, "max_reconciliation_error_cny": "0", "no_duplicate_fund_windows": true, "no_current_weight_backfill": true, "issues": 0}`
- archive-weight-verification.json：`{"historical_snapshots_checked": 3558, "indices_checked": 323, "raw_constituent_rows": 404672, "original_xls_samples_passed": 2, "strict_daily_pit_completed": 0, "no_date_fill": true, "no_normalization": true, "issues": 0}`
- two-view-verification.json：`{"calendar_windows_checked": 249, "index_groups_reconciled": 10, "max_index_vs_etf_error_cny": "0", "sector_returns_recomputed": 7657, "last_usable_date": "2026-12-28", "no_enhanced_benchmark_pooling": true, "issues": 0}`
- static-package-verification.json：`{"files": 81, "total_mib": 200.6, "largest_file_mib": 19.99, "split_datasets_deep_compared": 3, "no_raw_evidence_or_credentials": true, "local_links_valid": true, "remote_published": false}`

真实Chrome部署包验收：全部交互检查通过；本轮直接载入dist中的分片脚本，验证三视角、下钻金额守恒及悬停。尚未验证GitHub服务器或其他设备实际联网访问。


[三视角与下钻口径](THREE_VIEW_NAVIGATION_AUDIT.md)；[逐ETF逐窗口纳入原因](industry-etf-window-coverage.csv)；[逐报告隔离原因](industry-report-exclusions.csv)。
