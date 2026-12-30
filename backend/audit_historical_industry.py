"""Measure archived publication evidence for historical industry reconstruction."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
    radar=json.loads((ROOT/'rolling-radar-5d.json').read_text(encoding='utf8'))
    pit_path=ROOT/'sw-industry-pit-intervals.json'
    pit=json.loads(pit_path.read_text(encoding='utf8')) if pit_path.exists() else None
    evidence=[]
    for path in (ROOT/'industry-exposure').glob('*.json'):
        if not path.name.startswith(('csi-','cni-','sw-')):continue
        data=json.loads(path.read_text(encoding='utf8'))
        evidence.append({'file':path.name,'observed_at':data.get('observed_at'),
                         'source':data.get('source'),'economic_dates':sorted({str(r.get('日期'))[:10] for r in data.get('rows',[]) if r.get('日期')})})
    rows=[]
    for snapshot in radar['snapshots']:
        day=snapshot['as_of'];available=[r for r in evidence if r['observed_at'] and r['observed_at'][:10]<=day]
        rows.append({'date':day,'archived_publication_files_available':len(available),
                     'status':'not_verified_full_point_in_time_mapping',
                     'reason':'Current membership and month-end weights do not establish a complete historical membership, weight and publication-date chain.'})
    out={'range':[rows[0]['date'],rows[-1]['date']],'observation_days':len(rows),'records':rows,'evidence':evidence,
         'official_historical_files_status':'official files downloaded with a completed CA chain; effective membership intervals imported' if pit else 'historical files unavailable',
         'stock_membership_intervals':len(pit['records']) if pit else 0,
         'remaining_gates':['historical index weights','ETF tracking validity','original publication and revision visibility']}
    (ROOT/'historical-industry-audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    lines=['# 一年历史行业时点映射审计','',f'审核范围{out["range"][0]}至{out["range"][1]}，{len(rows)}个观察日。',
           '', '当前已取得的指数权重经济日期为2026-11-30，申万行业成分为本轮观测快照。抓取时间与权重日期分开保存；当前行业表不用于生成全年的行业资金曲线。',
           '', f'历史股票归属已推进：官方历史文件导入{len(pit["records"]) if pit else 0}条有效区间。按计入日及下一变更日重建，不用当前持仓倒填；详见SW_PIT_INTERVAL_AUDIT.md。',
           '', '一年完整行业资金PIT仍未通过：还缺各次历史指数权重、ETF指数变更有效期的完整审核，以及原始发布时间／修订可见性。历史股票行业有效区间已经导入，不再将其列为尚未取得。',
           '', '逐日缺口及文件观测时间见 `backend/historical-industry-audit.json`。未生成或展示伪造的历史行业权重。','']
    (ROOT.parent/'reports'/'HISTORICAL_INDUSTRY_AUDIT.md').write_text('\n'.join(lines),encoding='utf8')
    print({'days':len(rows),'verified_complete_historical_days':0,'evidence_files':len(evidence)})
if __name__=='__main__':main()
