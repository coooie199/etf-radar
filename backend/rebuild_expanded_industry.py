"""Rebuild the industry product only after the existing report collector finishes."""
import json
import argparse
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
EVIDENCE = ROOT / 'expanded-industry-rebuild-evidence.json'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--restart-from', choices=['build_disclosed_industry_history.py'])
    args = parser.parse_args()
    folder = ROOT / 'historical-holdings'
    queue, plan = read(folder / 'collection-queue.json'), read(folder / 'report-plan.json')
    queue_ids = {r['document']['ID'] for r in queue['records']}
    plan_ids = {r['document']['ID'] for r in plan['records']}
    if queue['target_codes'] != plan['target_codes'] or queue_ids != plan_ids:
        raise RuntimeError('Collector has not committed the expanded plan; refuse stale recompute')
    documents = ROOT / 'announcement-evidence' / 'documents'
    missing = [identifier for identifier in queue_ids if not all((documents / (identifier + suffix)).is_file()
                                                       for suffix in ('.pdf', '.txt'))]
    if missing:
        raise RuntimeError(f'{len(missing)} planned reports lack cached PDF or text; collector may still be running')
    steps = [
        'build_report_period_industry.py', 'test_report_period_industry.py',
        'build_disclosed_industry_history.py', 'test_disclosed_industry_history.py',
        'build_industry_drilldown.py', 'test_industry_drilldown.py',
        'audit_unresolved_and_daily_weights.py', 'report_disclosed_industry_history.py',
        'report_historical_weight_progress.py', 'report_two_views.py', 'test_two_views.py',
        'build_project_review.py', 'test_project_review.py', 'report_supplement_progress.py',
        'prepare_site.py', 'test_static_package.py',
        'report_supplement_progress.py', 'prepare_site.py', 'test_static_package.py',
    ]
    result = (read(EVIDENCE) if EVIDENCE.exists() else
              {'started_at_utc': datetime.now(timezone.utc).isoformat(),
               'target_etfs': len(queue['target_codes']), 'planned_reports': len(queue_ids),
               'planned_report_rows': len(queue['records']), 'cached_report_pairs': len(queue_ids),
               'steps': [], 'success': False})
    done = result['steps']
    if args.restart_from:
        archive = EVIDENCE.with_name('expanded-industry-rebuild-evidence-before-csv-fix.json')
        archive.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        result['steps'] = done = done[:steps.index(args.restart_from)]
    if any(row['script'] != script or row['exit_code'] for row, script in zip(done, steps)):
        raise RuntimeError('Existing rebuild evidence cannot be resumed safely')
    for script in steps[len(done):]:
        completed = subprocess.run([sys.executable, str(ROOT / script)], cwd=PROJECT,
                                   text=True, capture_output=True, encoding='utf-8', errors='replace')
        row = {'script': script, 'exit_code': completed.returncode,
               'output_tail': completed.stdout[-2500:], 'error_tail': completed.stderr[-2500:]}
        result['steps'].append(row)
        EVIDENCE.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        summary = completed.stdout[-300:].encode('ascii', errors='replace').decode('ascii')
        print(script, completed.returncode, summary, flush=True)
        if completed.returncode:
            print(completed.stderr[-2500:], file=sys.stderr)
            raise SystemExit(completed.returncode)
    result['success'] = True
    result['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
    EVIDENCE.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
