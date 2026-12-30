"""Verify and unpack the reviewed site. No secrets or model service are involved."""
import hashlib,json,zipfile,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
def main():
    manifest=json.loads((ROOT/'release/manifest.json').read_text(encoding='utf8'))
    combined=ROOT/'site.zip';digest=hashlib.sha256()
    with combined.open('wb') as out:
        for part in manifest['parts']:
            path=ROOT/part['path'];raw=path.read_bytes()
            assert len(raw)==part['bytes'] and hashlib.sha256(raw).hexdigest()==part['sha256'],'Release part damaged'
            out.write(raw);digest.update(raw)
    assert digest.hexdigest()==manifest['sha256'],'Release damaged'
    target=ROOT/'_site';target.mkdir(exist_ok=True)
    with zipfile.ZipFile(combined) as z:
        assert sum(v.file_size for v in z.infolist())<1024**3
        for info in z.infolist():
            path=(target/info.filename).resolve()
            assert target.resolve() in path.parents,'Invalid archive member'
        z.extractall(target)
    site=json.loads((target/'deployment-manifest.json').read_text(encoding='utf8'))
    for row in site['files']:
        raw=(target/row['path']).read_bytes()
        assert len(raw)==row['bytes'] and hashlib.sha256(raw).hexdigest()==row['sha256'],row['path']
    combined.unlink();print({'files':len(site['files']),'as_of':manifest['as_of'],'checked':True})
if __name__=='__main__':main()
