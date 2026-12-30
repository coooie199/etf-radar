# 自动更新运行记录

```json
{
  "as_of": "2026-12-29",
  "previous_valid_date": "2026-12-29",
  "started_at_beijing": "2026-12-30T15:20:35.983653+08:00",
  "run_kind": "offline_rebuild",
  "steps": [
    "audit_nav_pending",
    "audit_share_nav_jumps",
    "build_rolling_radar",
    "build_etf_flows",
    "build_sector_crossborder",
    "build_latest_industry",
    "test_latest_industry",
    "build_attribution",
    "verify_rolling_latest",
    "build_disclosed_industry_history",
    "build_industry_drilldown"
  ],
  "production_sla_met": false,
  "result": "partial",
  "finished_at_beijing": "2026-12-30T15:30:33.493803+08:00",
  "note": "有效输入已重算；缺失单列。现有已审核映射与事件保留，新公告和新基金待人工复核。"
}
```

申赎采用份额变化×同日单位净值；缺失不填零；新事件需人工证据确认；未达到连续十交易日07:30验收。
