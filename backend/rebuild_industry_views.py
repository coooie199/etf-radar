"""Fail-fast local holdings/industry rebuild and audit; no network or deployment.

Run after collect_historical_fund_reports.py and recent market collectors finish.
This is not evidence of a scheduled production update or a 07:30 SLA pass.
"""
import json,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parent
STEPS=('build_stock_identity_evidence.py','build_report_period_industry.py','test_report_period_industry.py',
       'build_disclosed_industry_history.py','test_disclosed_industry_history.py',
       'build_industry_drilldown.py','test_industry_drilldown.py',
       'build_archive_weight_coverage.py','test_archive_weight_coverage.py','build_index_industry_history_view.py',
       'audit_unresolved_and_daily_weights.py','test_two_views.py',
       'report_disclosed_industry_history.py','report_two_views.py','report_historical_weight_progress.py',
       'report_supplement_progress.py','report_industry_expansion.py','build_project_review.py','test_project_review.py')
def main():
    status={'started_at_utc':datetime.now(timezone.utc).isoformat(),'kind':'local_industry_rebuild_not_production_sla','steps':[],'result':'running'}
    folder=ROOT/'update-logs';folder.mkdir(exist_ok=True)
    try:
        for script in STEPS:
            print('RUN',script,flush=True)
            result=subprocess.run([sys.executable,str(ROOT/script)],cwd=ROOT.parent,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace')
            (folder/('industry-rebuild-'+script.removesuffix('.py')+'.log')).write_text(result.stdout,encoding='utf8')
            status['steps'].append({'script':script,'exit_code':result.returncode})
            print(result.stdout[-1600:],flush=True)
            if result.returncode:raise RuntimeError(script+' failed; later publication steps were not run')
        status['result']='success'
    except Exception as error:
        status.update(result='failed',error=str(error));raise
    finally:
        status['finished_at_utc']=datetime.now(timezone.utc).isoformat()
        (ROOT/'industry-rebuild-status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf8')
if __name__=='__main__':main()
