"""Build a standalone static site without copying research source archives."""
import hashlib,json,re,shutil
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit,unquote
ROOT=Path(__file__).resolve().parent.parent
MAX_SCRIPT_BYTES=20*1024*1024

def split_script(source):
    text=source.read_text(encoding='utf8')
    match=re.fullmatch(r'\s*window\.([A-Z_0-9]+)\s*=\s*(\{.*\})\s*;?\s*',text,re.S)
    if not match:raise ValueError('Large JS is not a supported data assignment: '+source.name)
    variable=match[1];data=json.loads(match[2]);snapshots=data.pop('snapshots',None)
    if not isinstance(snapshots,list):raise ValueError('Large data file has no snapshot array')
    data['snapshots']=[];stem=source.stem
    result=[(stem+'.init.js','window.'+variable+'='+json.dumps(data,ensure_ascii=False,separators=(',',':'))+';')]
    prefix='window.'+variable+'.snapshots.push(';buffer=[];size=len(prefix)+2;part=1
    for snapshot in snapshots:
        item=json.dumps(snapshot,ensure_ascii=False,separators=(',',':'));length=len(item.encode('utf8'))+1
        if size+length>MAX_SCRIPT_BYTES and buffer:
            result.append((f'{stem}.part-{part:03}.js',prefix+','.join(buffer)+');'));part+=1;buffer=[];size=len(prefix)+2
        if size+length>MAX_SCRIPT_BYTES:raise ValueError('A single snapshot exceeds upload budget')
        buffer.append(item);size+=length
    if buffer:result.append((f'{stem}.part-{part:03}.js',prefix+','.join(buffer)+');'))
    return result
class References(HTMLParser):
    def __init__(self):super().__init__();self.paths=[]
    def handle_starttag(self,tag,attrs):
        for key,value in attrs:
            if key in ('src','href') and value:
                url=urlsplit(value)
                if not url.scheme and not url.netloc and url.path:self.paths.append(unquote(url.path))
def main():
    target=ROOT/'dist';target.mkdir(exist_ok=True)
    manifest_path=target/'deployment-manifest.json'
    previous=json.loads(manifest_path.read_text(encoding='utf8')) if manifest_path.exists() else {'files':[]}
    paths={ROOT/name for name in ('index.html','real-radar.html','real-radar.js','real-radar.css')}
    parser=References();parser.feed((ROOT/'real-radar.html').read_text(encoding='utf8'))
    paths.update(ROOT/p for p in parser.paths if p.startswith('data/generated/') and p.endswith('.js'))
    paths.update((ROOT/'reports').glob('*.md'))
    paths.update((ROOT/'reports').glob('project-review-*.csv'))
    paths.update((ROOT/'reports').glob('project-review-*.json'))
    paths.update((ROOT/'reports').glob('mapping-*.csv'))
    paths.update((ROOT/'reports').glob('industry-*.csv'))
    paths.update((ROOT/'reports').glob('index-data-request-*.csv'))
    paths.update((ROOT/'reports').glob('latest-industry-*.csv'))
    paths.update((ROOT/'docs').glob('*.md'))
    paths.update((ROOT/'docs').glob('*.html'))
    paths.update((ROOT/'reports/archive').glob('PROJECT_REVIEW_before_latest_weight_strategy.md'))
    paths.update(ROOT/'backend'/p for p in ('latest-industry-estimate.json','agent-attribution-facts.json'))
    for page in ('index.html','real-radar.html'):
        parser=References();parser.feed((ROOT/page).read_text(encoding='utf8'))
        for relative in parser.paths:
            source=(ROOT/relative).resolve()
            if not source.is_relative_to(ROOT) or not source.is_file():raise ValueError('Invalid site reference: '+relative)
            paths.add(source)
    records=[];replacements={}
    for source in sorted(paths):
        relative=source.relative_to(ROOT);dest=target/relative
        if source.suffix=='.js' and source.stat().st_size>MAX_SCRIPT_BYTES:
            names=[]
            for name,content in split_script(source):
                part=dest.with_name(name);part.parent.mkdir(parents=True,exist_ok=True);part.write_text(content,encoding='utf8')
                rel=part.relative_to(target).as_posix();names.append(rel);records.append({'path':rel})
            replacements[relative.as_posix()]=names;continue
        dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,dest)
        records.append({'path':relative.as_posix()})
    for page in ('index.html','real-radar.html'):
        path=target/page;text=path.read_text(encoding='utf8')
        for original,parts in replacements.items():
            text=text.replace('<script src="'+original+'"></script>',''.join('<script src="'+name+'"></script>' for name in parts))
        text=re.sub(r'href="http://127\.0\.0\.1:8765/[^\"]*"', 'href="docs/ONLINE_VERSION.md"',text)
        path.write_text(text,encoding='utf8')
    # The public site has no local write service. Explain that directly at local-only links.
    js=target/'real-radar.js'
    content=js.read_text(encoding='utf8')
    content=re.sub(r'href="http://127\.0\.0\.1:8765/[^\"]*"','href="docs/ONLINE_VERSION.md"',content)
    js.write_text(content,encoding='utf8')
    for name,source in [('README.md',ROOT/'docs/deployment/README.md'),('.github/workflows/pages.yml',ROOT/'docs/deployment/pages.yml')]:
        if source.exists():
            path=target/name;path.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,path);records.append({'path':name})
    (target/'.nojekyll').write_text('',encoding='utf8');records.append({'path':'.nojekyll'})
    current={r['path'] for r in records}
    # Remove only obsolete generated JS identified by the prior build manifest.
    # Raw evidence is outside dist; validate resolved paths before any removal.
    for old in previous['files']:
        path=(target/old['path']).resolve()
        if old['path'] not in current and path.suffix=='.js':
            if not path.is_relative_to(target.resolve()):raise ValueError('Unsafe old manifest path')
            if path.is_file():path.unlink()
    for row in records:
        path=target/row['path'];row.update(bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    result={'files':records,'bytes':sum(r['bytes'] for r in records),
            'split_scripts':replacements,'max_data_script_bytes':MAX_SCRIPT_BYTES,
            'note':'Static deployment files only. Local backend evidence remains intact and is not part of this public package. No remote publication performed.'}
    (target/'deployment-manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'files':len(records),'size_mb':round(result['bytes']/1048576,1),'folder':str(target)},ensure_ascii=False))
if __name__=='__main__':main()
