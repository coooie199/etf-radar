"""Only changed public source files since the staged upload; no runtime files."""
import json,hashlib
from prepare_git_upload import ROOT,S,OUT,allowed
def main():
    manifest=json.loads((OUT/'manifest.json').read_text(encoding='ascii'));old={r['path']:r['sha256'] for r in manifest['files']};entries=[]
    for p in sorted(S.rglob('*')):
        if not p.is_file() or not allowed(p):continue
        raw=p.read_bytes();rel=p.relative_to(S).as_posix()
        if old.get(rel)==hashlib.sha256(raw).hexdigest():continue
        content=raw.decode('utf8')
        if '\ufffd' in content:raise ValueError(rel)
        entries.append({'path':rel,'mode':'100644','type':'blob','content':content})
    target=OUT/'batch-067.json';target.write_text(json.dumps(entries,ensure_ascii=True,separators=(',',':')),encoding='ascii')
    print({'files':len(entries),'bytes':target.stat().st_size,'paths':[r['path'] for r in entries]})
if __name__=='__main__':main()
