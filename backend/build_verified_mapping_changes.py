"""已人工读过公告生效段落的指数名称/编制范围变更证据。"""
import hashlib
import json
from build_universe import ROOT

# 日期来自逐份公告的“生效”或“自...起”段落，保留原文供复核。
CHANGES = [
    ('159638', '2026-08-28', 'index_name_and_methodology_revision', 'AN202608261828495059',
     '中证高端装备细分50指数', '中证智选航空航天科技指数'),
    ('159526', '2025-12-15', 'index_constituent_scope_revision', 'AN202512111798377507', None, None),
    ('159535', '2026-12-15', 'index_constituent_scope_revision', 'AN202612111832631343', None, None),
    ('159847', '2025-12-15', 'index_constituent_scope_revision', 'AN202512101797762092', None, None),
    ('562360', '2025-12-31', 'index_constituent_scope_revision', 'AN202512301811403340', None, None),
    ('563050', '2026-06-15', 'index_constituent_scope_revision', 'AN202606101823430936', None, None),
    ('563150', '2026-12-14', 'index_constituent_scope_revision', 'AN202612131832674243', None, None),
    ('510880', '2026-12-14', 'index_methodology_revision', 'AN202612081832489810', None, None),
    ('520810', '2026-12-14', 'index_methodology_revision', 'AN202612101832536411', None, None),
    ('516590', '2026-12-14', 'index_methodology_revision', 'AN202612101832536412', None, None),
    ('563020', '2026-12-14', 'index_methodology_revision', 'AN202612101832536408', None, None),
    ('513140', '2026-12-14', 'index_methodology_revision', 'AN202612081832489820', None, None),
    ('513230', '2025-12-15', 'index_methodology_revision', 'AN202512131799427864', None, None),
]


def main():
    mappings = {x['code']: x for x in json.loads((ROOT / 'official-mappings.json').read_text(encoding='utf8'))['records']}
    records = []
    for code, day, kind, document_id, before, after in CHANGES:
        pdf = ROOT / 'announcement-evidence' / 'documents' / f'{document_id}.pdf'
        raw = pdf.read_bytes()
        assert raw.startswith(b'%PDF-')
        records.append({'etf_code': code, 'official_index_code': mappings[code]['official_index_code'],
                        'effective_date': day, 'change_type': kind,
                        'before_index_name': before, 'after_index_name': after,
                        'source_document_id': document_id,
                        'source_url': f'https://pdf.dfcfw.com/pdf/H2_{document_id}_1.pdf',
                        'source_pdf_sha256': hashlib.sha256(raw).hexdigest(),
                        'review_note': ('公告写明指数更名并修订编制方案' if kind == 'index_name_and_methodology_revision'
                                        else '公告写明标的指数纳入北交所股票并修订招募说明书' if kind == 'index_constituent_scope_revision'
                                        else '公告写明指数编制方案修订及实施日'),
                        'calculation_guard': '跨生效日的行业标签和指数收益窗口须单独审核可比性'})
    (ROOT / 'verified-mapping-changes.json').write_text(json.dumps({'records': records,
        'note': '仅收录已读公告生效段落的事件；未收录不代表没有变更。'}, ensure_ascii=False, indent=2), encoding='utf8')
    print('confirmed change notices', len(records))


if __name__ == '__main__':
    main()
