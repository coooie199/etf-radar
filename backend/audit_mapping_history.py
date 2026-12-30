"""以基期/近期招募说明书和公告标题筛查历史指数映射；保留不确定性。"""
import json
import re
import hashlib
from collections import Counter, defaultdict
from pathlib import Path
from build_universe import ROOT

BASE, END = '2025-12-11', '2026-12-18'
DOCS = ROOT / 'announcement-evidence' / 'documents'


def compact(value):
    return re.sub(r'\s+', '', value or '')


def main():
    mappings = [x for x in json.loads((ROOT / 'official-mappings.json').read_text(encoding='utf8'))['records']
                if x['product'].get('assetClassEn') == 'Equity']
    catalog=json.loads((ROOT/'all-index-catalog.json').read_text(encoding='utf8'))['records']
    full_names={x['code']:x['points'][0].get('indexNameCnAll') for x in catalog if x.get('points')}
    plans = json.loads((ROOT / 'mapping-document-plan.json').read_text(encoding='utf8'))['plans']
    by_code = defaultdict(list)
    for plan in plans:
        by_code[plan['code']].append(plan)
    results = []
    for mapping in mappings:
        code = mapping['code']
        all_path = ROOT / 'announcement-evidence' / 'mapping-all-lists' / f'{code}.json'
        all_rows = json.loads(all_path.read_text(encoding='utf8'))['records'] if all_path.exists() else []
        current_name = compact(mapping['index_name'])
        index_code = mapping['official_index_code']
        full_name=compact(full_names.get(index_code))
        documents = []
        for plan in by_code[code]:
            text_path = DOCS / (plan['document_id'] + '.txt')
            pdf_path = DOCS / (plan['document_id'] + '.pdf')
            if text_path.exists():
                text = compact(text_path.read_text(encoding='utf8'))
                documents.append({**plan, 'available': True, 'index_name_found': current_name in text,
                                  'index_full_name_found': bool(full_name and full_name in text),
                                  'index_code_found': index_code in text,
                                  'index_code_in_context': bool(re.search(
                                      r'(?:指数代码|标的指数|跟踪指数|拟合指数).{0,30}?' + re.escape(index_code), text)),
                                  'source_url': f'https://pdf.dfcfw.com/pdf/H2_{plan["document_id"]}_1.pdf',
                                  'pdf_sha256': hashlib.sha256(pdf_path.read_bytes()).hexdigest() if pdf_path.exists() else None})
            else:
                documents.append({**plan, 'available': False})
        in_window = [r for r in all_rows if BASE <= r['PUBLISHDATE'][:10] <= END]
        def link(row):
            return {'date': row['PUBLISHDATE'][:10], 'title': row['TITLE'], 'id': row['ID'],
                    'url': f'https://pdf.dfcfw.com/pdf/H2_{row["ID"]}_1.pdf'}
        index_flags = [link(r) for r in in_window if re.search(
            r'(?:变更|更换|调整|修订|修改).{0,30}(?:标的指数|跟踪指数|指数名称|业绩比较基准)|'
            r'(?:标的指数|跟踪指数|指数名称|业绩比较基准).{0,30}(?:变更|更换|调整)', r['TITLE'])]
        methodology_flags = [link(r) for r in in_window if re.search(
            r'(?:标的指数|跟踪指数).{0,40}(?:纳入|调整|修订编制|修改编制)|'
            r'(?:指数编制方案|指数编制方法).{0,30}(?:变更|调整|修订)', r['TITLE'])]
        rename_flags = [link(r) for r in in_window if re.search(r'变更基金名称|基金更名', r['TITLE'])]
        old = mapping['product']['inceptionDate'] <= BASE
        roles = {d['role'] for d in documents}
        anchors_complete = 'latest' in roles and (not old or 'baseline' in roles)
        anchors_match = anchors_complete and all(d.get('available') and
            (d.get('index_name_found') or d.get('index_full_name_found') or d.get('index_code_in_context')) for d in documents)
        baseline_doc = next((d for d in documents if d['role'] == 'baseline'), None)
        latest_doc = next((d for d in documents if d['role'] == 'latest'), None)
        name_transition_candidate = bool(baseline_doc and latest_doc and baseline_doc.get('available')
            and latest_doc.get('available') and baseline_doc.get('index_name_found') != latest_doc.get('index_name_found'))
        if not all_path.exists() or not anchors_complete or not anchors_match:
            status = 'needs_document_review'
        elif index_flags or methodology_flags or rename_flags or name_transition_candidate:
            status = 'change_notice_review'
        else:
            status = 'endpoint_documents_consistent'
        results.append({'code': code, 'inception': mapping['product']['inceptionDate'],
                        'current_index_code': index_code, 'current_index_name': mapping['index_name'],
                        'current_mapping_source': mapping['source'], 'old_at_base': old,
                        'all_announcement_list_available': all_path.exists(), 'documents': documents,
                        'index_change_title_candidates': index_flags,
                        'index_methodology_title_candidates': methodology_flags,
                        'rename_title_candidates': rename_flags,
                        'index_name_transition_candidate': name_transition_candidate,
                        'status': status})
    counts = dict(Counter(r['status'] for r in results))
    result = {'window': [BASE, END], 'equity_etfs': len(results), 'status_counts': counts,
              'records': results, 'caution': '标题筛查及两端文件一致只能提供支持证据，不能单独证明窗口中每天的映射未变；名称变更亦不必然代表指数代码变更。'}
    (ROOT / 'mapping-history-audit.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps({'counts': counts, 'all_lists': sum(r['all_announcement_list_available'] for r in results),
                      'index_flags': sum(bool(r['index_change_title_candidates']) for r in results),
                      'methodology_flags': sum(bool(r['index_methodology_title_candidates']) for r in results),
                      'rename_flags': sum(bool(r['rename_title_candidates']) for r in results)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
