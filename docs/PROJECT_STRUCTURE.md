# 项目目录与部署准备

## 日常入口

- `real-radar.html`：当前雷达网页。
- `index.html`：跳转到当前雷达。
- `README.md`：运行方式与目录索引。

## 一级目录

| 目录 | 内容 | 部署时如何处理 |
|---|---|---|
| `backend/` | Python采集、清洗、映射、资金流计算、验证脚本；SQLite和完整原始证据 | 保留本地；静态网页不需要上传全部内容 |
| `data/generated/` | 网页读取的JavaScript数据快照、映射表及更新状态 | 随网页发布 |
| `reports/` | 数据覆盖、映射、剩余缺口、历史PIT和时效审计报告 | 当前报告随网页发布；原始证据留本地 |
| `reports/archive/` | 早期阶段报告，供历史对照 | 保留；不放当前发布包 |
| `docs/` | 设计手册、项目结构、历史说明和早期验证记录 | 保留作开发文档 |
| `archive/` | 旧模拟演示和旧宽基页面 | 保留历史版本，不进入发布包 |
| `browser-check/` | 最新浏览器验收截图；后续测试会重建临时文件 | 不进入发布包 |
| `dist/` | 自动生成的纯静态网站发布目录 | 未来只发布这个目录；目前未上传 |

## backend 内部目录

| 目录 | 内容 |
|---|---|
| `announcement-evidence/` | 基金公告原文、PDF、解析文本等复核依据，约4.2GB，保留 |
| `audit-evidence/` | 接口探测、修订及核验记录 |
| `evidence/` | 较早阶段的核验依据 |
| `exchange/` | 交易所和指数目录原始响应、页面与脚本 |
| `fund-history/` | 逐只基金历史净值、分红拆分页面及采集记录 |
| `industry-raw/` | 沪深历史份额、指数行情和产品映射等原始缓存 |
| `industry-exposure/` | 申万成分、中证／国证权重、历史行业种子与按日期归档的快照 |
| `official-nav/` | 上交所官方PCF日终净值证据 |
| `profiles/` | 基金基本资料与跟踪标的原始页面、解析结果 |
| `roster-audit/` | 上市清单核对、代码差额与来源检查 |
| `supplements/` | 历史缺失与每日净值增量补采的原始响应 |
| `raw/` | 早期参考数据接口响应 |
| `invalid-cache/` | 曾被拒绝的空响应或异常缓存，作为来源问题证据保留 |
| `update-logs/` | 每次更新的执行日志，保留 |

backend根目录的`.py`为脚本，`.json`为中间结果、映射及审计台账，`history.sqlite`为标准化数据。它们仍有相互引用，因此暂不搬动底层数据路径。

## 本轮清理

删除浏览器测试用户目录、临时渲染页面、重复测试截图和Python编译缓存，约150.6MB。保留最新截图、所有原始数据、公告、映射、计算结果、来源记录和审计报告。删除对象清单见`reports/cleanup-manifest.json`。

## 部署准备

运行 `python backend/prepare_site.py` 重建 `dist/`。生成器只复制当前页面、网页数据、当前报告及页面直接引用的静态文件，并检查本地引用是否存在。完整复核数据继续留在原目录，不会因打包而删除。

本轮发布包约80.8MB，共25个文件。尚未上传GitHub或部署到外网；后续功能、数据变化后需要重新打包。


## 历史报告期补证文件

- `backend/historical-holdings/`：报告采集计划、公告目录；目标池用于补采，不冒充历史时点全量ETF池。
- `backend/historical-weights/`：历史权重接口实测响应，日期不匹配的响应不入库为历史权重。
- `backend/historical-report-industry.json`：报告期持仓、披露日期、逐股行业与历史敞口点。
- `data/generated/historical-report-industry.js`：网页历史报告期数据。
- `reports/HISTORICAL_WEIGHT_PROGRESS.md`：映射、历史采集、解析隔离及复算报告。
- 原始PDF和TXT继续保留在 `backend/announcement-evidence/documents/`。
