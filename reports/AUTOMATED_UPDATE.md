# 自动更新运行记录

```json
{
  "as_of": "2026-12-29",
  "previous_valid_date": "2026-12-29",
  "started_at_beijing": "2026-12-30T16:12:16.164417+08:00",
  "run_kind": "cloud_incremental",
  "steps": [
    "audit_nav_pending",
    "audit_share_nav_jumps",
    "build_rolling_radar",
    "build_etf_flows",
    "build_sector_crossborder"
  ],
  "production_sla_met": false,
  "nav": {
    "official_sse_rows": 931,
    "fallback_requested": 44,
    "issues": [
      {
        "code": "159501",
        "reason": "missing"
      },
      {
        "code": "159329",
        "reason": "missing"
      },
      {
        "code": "159509",
        "reason": "missing"
      },
      {
        "code": "159502",
        "reason": "missing"
      },
      {
        "code": "159518",
        "reason": "missing"
      },
      {
        "code": "159513",
        "reason": "missing"
      },
      {
        "code": "159529",
        "reason": "missing"
      },
      {
        "code": "159561",
        "reason": "missing"
      },
      {
        "code": "159605",
        "reason": "missing"
      },
      {
        "code": "159577",
        "reason": "missing"
      },
      {
        "code": "159607",
        "reason": "missing"
      },
      {
        "code": "159632",
        "reason": "missing"
      },
      {
        "code": "159612",
        "reason": "missing"
      },
      {
        "code": "159659",
        "reason": "missing"
      },
      {
        "code": "159687",
        "reason": "missing"
      },
      {
        "code": "159660",
        "reason": "missing"
      },
      {
        "code": "159696",
        "reason": "missing"
      },
      {
        "code": "159822",
        "reason": "missing"
      },
      {
        "code": "159941",
        "reason": "missing"
      },
      {
        "code": "512970",
        "reason": "missing"
      },
      {
        "code": "513050",
        "reason": "missing"
      },
      {
        "code": "513080",
        "reason": "missing"
      },
      {
        "code": "513100",
        "reason": "missing"
      },
      {
        "code": "513110",
        "reason": "missing"
      },
      {
        "code": "513220",
        "reason": "missing"
      },
      {
        "code": "513290",
        "reason": "missing"
      },
      {
        "code": "513030",
        "reason": "missing"
      },
      {
        "code": "513360",
        "reason": "missing"
      },
      {
        "code": "513390",
        "reason": "missing"
      },
      {
        "code": "513400",
        "reason": "missing"
      },
      {
        "code": "513500",
        "reason": "missing"
      },
      {
        "code": "513350",
        "reason": "missing"
      },
      {
        "code": "513650",
        "reason": "missing"
      },
      {
        "code": "513730",
        "reason": "missing"
      },
      {
        "code": "513850",
        "reason": "missing"
      },
      {
        "code": "513870",
        "reason": "missing"
      },
      {
        "code": "520830",
        "reason": "missing"
      },
      {
        "code": "520870",
        "reason": "missing"
      },
      {
        "code": "520580",
        "reason": "missing"
      },
      {
        "code": "530080",
        "reason": "missing"
      },
      {
        "code": "563280",
        "reason": "missing"
      }
    ],
    "szse_official_nav": "not_yet_validated; exact-date EM fallback"
  },
  "collection_warnings": [
    {
      "source": "official_shares",
      "date": "2026-12-29",
      "status": "cached_exact_verified_day",
      "reason": "CalledProcessError",
      "rows": 1742,
      "note": "仅复用同观察日已验证记录，不代表新交易日新增披露"
    }
  ],
  "nav_delayed_backfill": {
    "2026-12-25": {
      "official_sse_rows": 1,
      "fallback_requested": 4,
      "issues": [
        {
          "code": "159822",
          "reason": "missing"
        },
        {
          "code": "512970",
          "reason": "missing"
        },
        {
          "code": "563280",
          "reason": "missing"
        },
        {
          "code": "530080",
          "reason": "missing"
        }
      ],
      "szse_official_nav": "not_yet_validated; exact-date EM fallback"
    },
    "2026-12-28": {
      "official_sse_rows": 20,
      "fallback_requested": 3,
      "issues": [
        {
          "code": "512970",
          "reason": "missing"
        },
        {
          "code": "530080",
          "reason": "missing"
        },
        {
          "code": "563280",
          "reason": "missing"
        }
      ],
      "szse_official_nav": "not_yet_validated; exact-date EM fallback"
    }
  },
  "index_issues": [],
  "new_funds_pending_review": {},
  "industry_price_issues": [
    {
      "code": "sw-801880",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801880&period=DAY ("
    },
    {
      "code": "sw-801030",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801030&period=DAY ("
    },
    {
      "code": "sw-801750",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801750&period=DAY ("
    },
    {
      "code": "sw-801710",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801710&period=DAY ("
    },
    {
      "code": "sw-801170",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801170&period=DAY ("
    },
    {
      "code": "sw-801980",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801980&period=DAY ("
    },
    {
      "code": "sw-801140",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801140&period=DAY ("
    },
    {
      "code": "sw-801080",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801080&period=DAY ("
    },
    {
      "code": "sw-801970",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801970&period=DAY ("
    },
    {
      "code": "sw-801130",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801130&period=DAY ("
    },
    {
      "code": "sw-801200",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801200&period=DAY ("
    },
    {
      "code": "sw-801790",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801790&period=DAY ("
    },
    {
      "code": "sw-801770",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801770&period=DAY ("
    },
    {
      "code": "sw-801110",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801110&period=DAY ("
    },
    {
      "code": "sw-801180",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801180&period=DAY ("
    },
    {
      "code": "sw-801960",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801960&period=DAY ("
    },
    {
      "code": "sw-801050",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801050&period=DAY ("
    },
    {
      "code": "sw-801730",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801730&period=DAY ("
    },
    {
      "code": "sw-801150",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801150&period=DAY ("
    },
    {
      "code": "sw-801720",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801720&period=DAY ("
    },
    {
      "code": "sw-801210",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801210&period=DAY ("
    },
    {
      "code": "sw-801740",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801740&period=DAY ("
    },
    {
      "code": "sw-801160",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801160&period=DAY ("
    },
    {
      "code": "sw-801120",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801120&period=DAY ("
    },
    {
      "code": "sw-801230",
      "reason": "HTTPSConnectionPool(host='www.swsresearch.com', port=443): Max retries exceeded with url: /institute-sw/api/index_publish/trend/?swindexcode=801230&period=DAY ("
    }
  ],
  "announcement_check": {
    "requested_codes": 1767,
    "checked_codes": 388,
    "result": "partial"
  },
  "announcement_candidates": 121,
  "result": "failed",
  "finished_at_beijing": "2026-12-30T16:20:43.070068+08:00",
  "failure_reason": "CalledProcessError: Command '['/opt/hostedtoolcache/Python/3.12.16/x64/bin/python', '/home/runner/work/etf-radar/etf-radar/backend/build_latest_industry.py']' returned non-zero exit status 1."
}
```

申赎采用份额变化×同日单位净值；缺失不填零；新事件需人工证据确认；未达到连续十交易日07:30验收。
