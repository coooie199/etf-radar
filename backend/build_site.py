"""Build the public site entirely from checked-in sources and JSON data."""
import json,shutil,argparse
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
def build(target):
    target.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(ROOT/'frontend/index.html',target/'index.html')
    # Keep links to the original entry point valid.
    shutil.copyfile(ROOT/'frontend/index.html',target/'real-radar.html')
    for name in ('frontend','data/public','docs'):
        shutil.copytree(ROOT/name,target/name,dirs_exist_ok=True)
    if (ROOT/'reports').exists():
        (target/'reports').mkdir(exist_ok=True)
        for p in (ROOT/'reports').iterdir():
            if p.is_file() and p.suffix in ('.md','.csv','.json'):shutil.copyfile(p,target/'reports'/p.name)
    # Aliases are built only from validated public data, never a failed runtime candidate.
    (target/'backend').mkdir(exist_ok=True)
    for module,dest in [('LATEST_INDUSTRY','latest-industry-estimate.json'),('AGENT_ATTRIBUTION','agent-attribution-facts.json')]:
        p=ROOT/'data/public/modules'/(module+'.json')
        value=json.loads(p.read_text(encoding='utf8'))
        value['public_serialization_note']='公开标准化摘要；原始文件SHA指向原始计算文件，不是该摘要的字节哈希。逐只输入可从data/research重建；不发布本机原始证据路径。'
        (target/'backend'/dest).write_text(json.dumps(value,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    manifest=json.loads((ROOT/'data/public/manifest.json').read_text(encoding='utf8'))
    radar=json.loads((ROOT/'data/public/dates'/manifest['latest']/'ROLLING_RADAR.json').read_text(encoding='utf8'))
    gaps={'as_of':radar['as_of'],'complete_groups':radar['complete_groups'],'total_groups':len(radar['groups']),'incomplete_groups':[g for g in radar['groups'] if not g['complete']]}
    (target/'backend/radar-data-gaps-latest.json').write_text(json.dumps(gaps,ensure_ascii=False),encoding='utf8')
    (target/'.nojekyll').write_text('',encoding='utf8')
    print(json.dumps({'output':str(target),'latest':json.loads((target/'data/public/manifest.json').read_text(encoding='utf8'))['latest']}))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',default='_site');a=p.parse_args();build(ROOT/a.output)
