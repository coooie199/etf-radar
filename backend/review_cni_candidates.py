"""Final evidence tiers for all 233 CNI ETF mapping candidates and latest five-day input."""
import json
import sqlite3
from collections import Counter, defaultdict

from build_universe import ROOT

BASE, END = '2026-12-11', '2026-12-18'
WINDOW = [BASE, '2026-12-14', '2026-12-15', '2026-12-16', '2026-12-17', END]
RENAMES = {'399019': ('创业板中盘200指数','2026-06-15'),
           '980027': ('国证新能源电池指数','2026-09-21')}


def main():
    audit = json.loads((ROOT/'cni-document-history-audit.json').read_text(encoding='utf8'))['records']
    index_regimes={r['index_code']:r['effective_date'] for r in
                   json.loads((ROOT/'cni-index-regime-events.json').read_text(encoding='utf8'))['records']}
    notices = {r['etf_code']:r for r in json.loads((ROOT/'cni-announcement-audit.json').read_text(encoding='utf8'))['records']}
    db = sqlite3.connect(ROOT/'history.sqlite')
    results=[]
    for item in audit:
        code,index = item['etf_code'],item['index_code']
        prior,latest = item['documents']['baseline'],item['documents']['latest']
        new = item['listed'] > '2025-12-11'
        if not latest or not latest['tracking_name_found']:
            tier = 'unresolved_latest_document'
        elif not new and prior and prior['tracking_name_found'] and prior['code_in_tracking_context'] and latest['code_in_tracking_context']:
            tier = 'issuer_code_both_endpoints'
        elif new and latest['code_in_tracking_context']:
            tier = 'issuer_code_since_listing'
        elif not new and prior and prior['tracking_name_found']:
            tier = 'issuer_name_both_endpoints_provider_unique_code'
        elif new:
            tier = 'issuer_name_since_listing_provider_unique_code'
        elif index in RENAMES and prior:
            old_name,change_day = RENAMES[index]
            # The old name must be present in pre-change issuer document.
            path=ROOT/'announcement-evidence'/'documents'/f'{prior["document_id"]}.txt'
            compact=''.join(path.read_text(encoding='utf8').split()).replace(' ','')
            if old_name in compact and prior['published'] < change_day:
                tier = 'documented_provider_index_rename'
            else:
                tier = 'unresolved_old_document'
        else:
            tier = 'unresolved_old_document'
        dates = {r[0] for r in db.execute('SELECT s.date FROM shares s JOIN nav n ON s.code=n.code AND s.date=n.date WHERE s.code=? AND s.date BETWEEN ? AND ?', (code,BASE,END))}
        missing = [day for day in WINDOW if day not in dates]
        regime = index_regimes.get(index)
        crosses_regime = bool(regime and BASE < regime <= END)
        results.append({'etf_code':code,'index_code':index,'tracking_name':item['tracking_name'],
                        'listed':item['listed'],'evidence_tier':tier,
                        'current_mapping_candidate_supported':not tier.startswith('unresolved'),
                        'document_baseline':prior['url'] if prior else None,
                        'document_latest':latest['url'] if latest else None,
                        'change_title_count':len(notices[code]['flags']),
                        'missing_window_dates':missing,'index_regime_change_in_window':crosses_regime,
                        'five_day_candidate_eligible':not tier.startswith('unresolved') and not missing and not crosses_regime})
    db.close()
    summary={'records':len(results),'evidence_tiers':dict(Counter(r['evidence_tier'] for r in results)),
             'supported_current_candidates':sum(r['current_mapping_candidate_supported'] for r in results),
             'full_five_day_inputs':sum(not r['missing_window_dates'] for r in results),
             'index_regime_window_exclusions':sum(r['index_regime_change_in_window'] for r in results),
             'five_day_candidate_etfs':sum(r['five_day_candidate_eligible'] for r in results)}
    result={'window':WINDOW,'summary':summary,'records':results,
            'caution':'Candidate status is not a complete historical effective-dated mapping. Index group completeness and 31-sector classification remain open.'}
    (ROOT/'cni-reviewed-candidates.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':main()
