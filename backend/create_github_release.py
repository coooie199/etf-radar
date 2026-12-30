"""Package only checked public site files for a GitHub Actions deployment."""
import base64,hashlib,json,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
PART=2*1024*1024
def main():
    target=ROOT/'backend/deploy-build';target.mkdir(exist_ok=True)
    bundle=target/'site.zip';site=ROOT/'dist';manifest=json.loads((site/'deployment-manifest.json').read_text(encoding='utf8'))
    with zipfile.ZipFile(bundle,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for row in manifest['files']:
            path=site/row['path'];raw=path.read_bytes()
            assert hashlib.sha256(raw).hexdigest()==row['sha256']
            assert path.suffix not in ('.sqlite','.pdf','.pem') and not path.name.startswith('.env')
            z.writestr(row['path'],raw)
        z.write(site/'deployment-manifest.json','deployment-manifest.json')
    rows=[];out=target/'release';out.mkdir(exist_ok=True)
    with bundle.open('rb') as f:
        part=0
        while True:
            raw=f.read(PART)
            if not raw:break
            name=f'site-{part:03}.bin';(out/name).write_bytes(raw)
            rows.append({'path':'release/'+name,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()});part+=1
    day=json.loads((ROOT/'backend/rolling-radar-5d.json').read_text(encoding='utf8'))['snapshots'][-1]['as_of']
    data={'as_of':day,'parts':rows,'sha256':hashlib.sha256(bundle.read_bytes()).hexdigest(),'unpacked_bytes':manifest['bytes']}
    (out/'manifest.json').write_text(json.dumps(data,indent=2),encoding='utf8')
    print({'parts':len(rows),'compressed_mib':round(bundle.stat().st_size/1048576,1),'as_of':day})
if __name__=='__main__':main()
