"""Allowlist public files and stage text Git tree batches; exclude runtime material."""
import json,hashlib,re
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent;S=ROOT/'repository';OUT=ROOT/'backend/deploy-build/source-upload'
def allowed(p):
    r=p.relative_to(S);parts=r.parts
    if parts[0] in ('data',):return p.suffix in ('.json','.csv') or r.as_posix()=='data/research/certificates/sws-ca-bundle.pem'
    if parts[0] in ('backend','agent','tests'):return p.suffix=='.py' and '__pycache__' not in parts
    if parts[0]=='frontend':return p.suffix in ('.html','.css','.js')
    if parts[0] in ('docs','reports'):return p.suffix in ('.md','.csv','.json')
    if parts[0]=='.github':return p.suffix in ('.yml','.yaml')
    return r.as_posix() in ('README.md','requirements.txt','requirements-research.txt','.gitignore')
def main():
    OUT.mkdir(parents=True,exist_ok=True);entries=[];inventory=[];batches=[];size=0
    def flush():
        nonlocal entries,size
        if entries:
            name=f'batch-{len(batches):03}.json';path=OUT/name;path.write_text(json.dumps(entries,ensure_ascii=True,separators=(',',':')),encoding='ascii');batches.append({'file':name,'bytes':path.stat().st_size,'files':len(entries)});entries=[];size=0
    for p in sorted(S.rglob('*')):
        if not p.is_file() or not allowed(p):continue
        raw=p.read_bytes();text=raw.decode('utf8');rel=p.relative_to(S).as_posix()
        if '\ufffd' in text:raise ValueError('Replacement character '+rel)
        if re.search(r'(?:ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|sk-[A-Za-z0-9]{30,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)',text):raise ValueError('Credential pattern '+rel)
        entry={'path':rel,'mode':'100644','type':'blob','content':text};n=len(json.dumps(entry,ensure_ascii=True))
        if size+n>8_000_000:flush()
        entries.append(entry);size+=n;inventory.append({'path':rel,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
    flush();(OUT/'manifest.json').write_text(json.dumps({'files':inventory,'batches':batches},ensure_ascii=True),encoding='ascii')
    print({'files':len(inventory),'bytes':sum(r['bytes'] for r in inventory),'batches':len(batches),'largest_batch':max(b['bytes'] for b in batches)})
if __name__=='__main__':main()
