# 总览入口

当前主口径见 [最新五日行业估算审核](LATEST_INDUSTRY_ESTIMATE_AUDIT.md)：ETF申赎按最新可用指数权重分配；一年历史仅保留ETF及指数。旧版历史报告穿透研究文件保留复核，不代表当前主页面口径。

首次阅读优先看 [项目全景报告](PROJECT_REVIEW.md)。该报告按当前文件生成，统一采用明确观察日；下列专题报告可能保留过去阶段的口径和数量，引用时请看日期。

本轮补采、报告解析、未知敞口及最近日期恢复见 [行业覆盖扩展审核](INDUSTRY_EXPANSION_AUDIT.md)；与参考站的口径区别见 [估算口径对照](REFERENCE_METHOD_BOUNDARIES.md)。

# 审计报告入口

- `SOURCE_INTEGRATION_AUDIT.md`：本轮接入结果与来源限制。
- `FULL_ETF_HISTORY_AUDIT.md`：全部正式上市ETF的逐只历史数据覆盖。
- `NAV_DATA_AUDIT_REPORT.md`：份额与净值匹配及剩余缺失。
- `PRODUCT_REQUIREMENTS_AUDIT.md`：需求完成度、行业分类与跨境明细。
- `ETF_ROSTER_RECONCILIATION.md`：上市总数与每日份额池差额。
- `UPDATE_SLA_REPORT.md`：连续十个交易日07:30验收，未验证日期不计通过。
- `archive/`：较早阶段报告，保留历史证据，不代表当前结果。

报告内提到的 JSON 与 SQLite 文件位于 `../backend/`。

- `SW_PIT_INTERVAL_AUDIT.md`：申万官方历史股票行业区间，已导入完整文件。
- `HISTORICAL_INDUSTRY_AUDIT.md`：全年行业资金PIT剩余权重和发布时间缺口。
