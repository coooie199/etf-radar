"""Check staged upload size, local references and lossless snapshot splitting."""
import hashlib,json,re
from pathlib import Path
from prepare_site import References
ROOT=Path(__file__).resolve().parent.parent
def assignment(path):
    text=path.read_text(encoding='utf8');match=re.fullmatch(r'\s*window\.([A-Z_0-9]+)\s*=\s*(\{.*\})\s*;?\s*',text,re.S)
    if not match:raise AssertionError('Unsupported assignment: '+str(path))
    return match[1],json.loads(match[2])
def main():
    target=ROOT/'dist';manifest=json.loads((target/'deployment-manifest.json').read_text(encoding='utf8'))
    assert manifest['bytes']<1024**3
    for row in manifest['files']:
        p=target/row['path'];assert p.stat().st_size==row['bytes'] and p.stat().st_size<=20*1024**2
        assert hashlib.sha256(p.read_bytes()).hexdigest()==row['sha256']
        assert p.suffix.lower() not in ('.sqlite','.pdf','.pem') and not p.name.startswith('.env')
    for page in ('index.html','real-radar.html'):
        parser=References();parser.feed((target/page).read_text(encoding='utf8'))
        for name in parser.paths:assert (target/name).is_file(),name
    checked=0
    for original,parts in manifest['split_scripts'].items():
        variable,expected=assignment(ROOT/original);actual_variable,actual=assignment(target/parts[0]);assert variable==actual_variable
        for name in parts[1:]:
            text=(target/name).read_text(encoding='utf8');prefix='window.'+variable+'.snapshots.push('
            assert text.startswith(prefix) and text.endswith(');')
            actual['snapshots'].extend(json.loads('['+text[len(prefix):-2]+']'))
        assert actual==expected,'Lossy split: '+original
        checked+=1
    result={'files':len(manifest['files']),'total_mib':round(manifest['bytes']/1024**2,1),
            'largest_file_mib':round(max(r['bytes'] for r in manifest['files'])/1024**2,2),
            'split_datasets_deep_compared':checked,'no_raw_evidence_or_credentials':True,'local_links_valid':True,'remote_published':False}
    (ROOT/'backend/static-package-verification.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(result)
if __name__=='__main__':main()
