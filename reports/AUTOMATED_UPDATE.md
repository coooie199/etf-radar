# 自动更新运行记录

```json
{
  "as_of": "2026-12-30",
  "previous_valid_date": "2026-12-29",
  "started_at_beijing": "2026-12-31T04:19:18.894511+08:00",
  "run_kind": "cloud_incremental",
  "steps": [],
  "production_sla_met": false,
  "result": "failed",
  "finished_at_beijing": "2026-12-31T04:19:24.715461+08:00",
  "failure_reason": "CalledProcessError: Command '['/opt/hostedtoolcache/Python/3.12.16/x64/bin/python', '/home/runner/work/etf-radar/etf-radar/backend/collect_daily_shares.py', '--date', '2026-12-30']' returned non-zero exit status 1."
}
```

申赎采用份额变化×同日单位净值；缺失不填零；新事件需人工证据确认；未达到连续十交易日07:30验收。
