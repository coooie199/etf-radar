"""Resume the existing public archive queue after Retry-After, then publish locally."""
import json,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
    steps=[]
    for script in ('collect_archived_index_weights.py','build_archive_weight_coverage.py','test_archive_weight_coverage.py',
                   'build_index_industry_history_view.py','audit_unresolved_and_daily_weights.py','report_two_views.py','prepare_site.py'):
        result=subprocess.run([sys.executable,str(ROOT/script)],cwd=ROOT.parent,capture_output=True,text=True,encoding='utf8',errors='replace')
        steps.append({'script':script,'exit_code':result.returncode,'output':result.stdout[-5000:],'error':result.stderr[-1500:]})
        if result.returncode:break
    out={'completed_at':datetime.now(timezone.utc).isoformat(),'steps':steps,'success':all(r['exit_code']==0 for r in steps)}
    folder=ROOT/'historical-weights/retry-runs';folder.mkdir(exist_ok=True)
    (folder/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'.json')).write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    if not out['success']:raise SystemExit(1)
if __name__=='__main__':main()
