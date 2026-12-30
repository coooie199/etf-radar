# 行业 ETF 资金搬家雷达

将分散的 ETF 份额、单位净值与跟踪关系整理为「单只 ETF → 真实跟踪指数 → 行业与主题资金变化」，默认展示申万 31 行业资金估算，并支持独立查看指数、ETF、跨境和逐层下钻。

[打开网页](https://coooie199.github.io/etf-radar/) · [研究口径](docs/METHODOLOGY.md) · [部署与维护](docs/MAINTENANCE.md) · [更新状态](reports/AUTOMATED_UPDATE.md)

## 项目结构

| 目录 | 内容 |
| --- | --- |
| `backend/` | 官方与备用数据采集、标准化、映射、行业穿透、资金流计算、验证和构建源码 |
| `frontend/` | HTML、CSS、JavaScript；数据异步加载、缓存、日期切换和下钻 |
| `data/public/` | 网页用标准化 JSON，按观察日期分片；保留一年历史 |
| `data/research/` | 可重建计算环境的月度 CSV、公开持仓数值、映射及来源目录；没有原始报告全文 |
| `docs/` | 方法、维护与部署说明 |
| `reports/` | Markdown 研究审核与更新报告 |
| `tests/` | 编码、数据一致性、下钻汇总与真实浏览器测试 |
| `agent/` | 独立的本地补证、人工确认和规则归因模块；云端不调用收费模型 |
| `.github/workflows/` | 源码构建、定时增量、验证和 Pages 部署 |

## 在本地运行

需要 Python 3.11 或 3.12。以下命令均在仓库根目录运行：

```bash
python -m pip install -r requirements.txt
python tests/check_encoding.py
python tests/test_public_data.py
python backend/build_site.py
python -m http.server 8000 --directory _site
```

浏览器访问 `http://localhost:8000/`。网页通过相对路径加载 JSON，不能直接以 `file://` 打开。

## 重建计算与更新

```bash
python backend/hydrate_research.py
python backend/cloud_update.py --offline-check
python backend/persist_research.py
python backend/build_site.py
```

`--offline-check` 使用仓库内的规范化历史输入重算，不依赖原电脑上的数据库、PDF、手工审批库或隐藏文件。移除该参数即可尝试获取上一交易日数据。也可以使用 `--date YYYY-MM-DD` 指定交易日；不得早于已发布日期。

官方数据优先；份额与 NAV 必须代码、估值日期完全一致。上交所 PCF 仅使用明确对应上一交易日的正式单位净值，不能使用 IOPV。深交所正式 NAV 的稳定官方通道仍有待验证，当前缺项沿用东方财富同日单位净值。QDII 未披露的 NAV 保留缺失，不用前日值或收盘价填补。

申万初始目录与交易日历等可选深度采集工具需要 `python -m pip install -r requirements-research.txt`。日常资金计算与网页构建通过规范化输入运行，独立于这些可选数据包。

## 自动发布

仓库 Settings → Pages → Source 设置为 GitHub Actions。每次推送会测试并从源码构建部署。Actions 支持手动更新；北京时间工作日 06:50、13:20、21:20 安排重试，运行时再按交易日历选择观察日。定时任务可能延迟，不能保证 07:30；连续十交易日生产验收尚未通过。

更新候选只有通过日期、重复、覆盖和下钻核对才进入发布数据。采集失败或质量下降时恢复仓库中上一份已验证数据，仅显示失败状态与原因。成功更新的月度输入与网页分片通过 Actions 提交回仓库。

## 研究边界

- 净申赎是份额变化乘同日单位净值的估算，不代表实际交易账户或股票买卖。
- 最新行业为「最新五日＋注明日期的可用成分权重」估算；历史行业使用当时已披露持仓，未披露部分和未知归属单列，不用当前持仓倒填。
- 一年 ETF 与指数历史保留；行业历史并非全年逐日真实持仓 PIT。
- 跨境资金申赎不直接等于资本外流；暂停申赎与真正零申购需区分。
- 缺失不能按零处理。覆盖率必须区分 ETF 数量、规模和可识别行业部分。
- 自动摘要只陈述可引用数字与结构，不把原因猜测写成事实。

源代码借助 Codex 开发与核验。公开仓库不包含密钥、个人审批记录、第三方原始 PDF/HTML 或本地抓取档案；引用来源及结构化金融数值保留用于复核，使用时仍须遵守各数据源条款。

旧发布方式保留于 `rollback/static-release-20261230` 分支；新主分支不再依赖二进制压缩分块。
