"""Attach saved request URLs to previously collected exact-date EM NAV rows."""
import json
from pathlib import Path
from build_universe import ROOT

def main():
    changed=0
    for folder in [ROOT/'supplements'/'daily-nav'/'2026-12-21']:
        for evidence in folder.glob('*.json'):
            saved=json.loads(evidence.read_text(encoding='utf8'))
            rows=(saved.get('response',{}).get('Data') or {}).get('LSJZList') or []
            if len(rows)!=1:continue
            code=evidence.stem;target=ROOT/'fund-history'/f'{code}.json'
            if not target.exists():continue
            data=json.loads(target.read_text(encoding='utf8'))
            for row in data['nav_rows']:
                if row['FSRQ']==rows[0]['FSRQ'] and row['DWJZ']==rows[0]['DWJZ']:
                    if row.get('source_url')!=saved['url']:
                        row['source_url']=saved['url'];changed+=1
                    break
            else:continue
            target.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    print(changed)

if __name__=='__main__':main()
