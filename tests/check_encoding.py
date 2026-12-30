"""UTF-8/replacement-character gate; never attempts to decode binary files."""
import sys,subprocess,codecs
from pathlib import Path
EXT={'.py','.js','.css','.html','.md','.json','.csv','.yml','.yaml','.txt','.toml','.ini','.pem'}
SKIP={'.git','__pycache__','node_modules','.venv','browser-check','agent-data','archive','dist','_site'}
def check(root):
    errors=[];count=0
    try:
        if not (root/'.git').exists():raise FileNotFoundError('Not a checkout')
        names=subprocess.check_output(['git','ls-files','-z','--cached','--others','--exclude-standard'],cwd=root,stderr=subprocess.DEVNULL).decode('utf8').split('\0')
        paths=[root/n for n in set(names) if n]
    except (subprocess.CalledProcessError,FileNotFoundError):paths=root.rglob('*')
    for p in paths:
        if not p.is_file() or p.suffix.lower() not in EXT or SKIP.intersection(p.relative_to(root).parts):continue
        if p.relative_to(root).parts[0]=='backend' and p.suffix!='.py':continue
        try:
            count+=1;bad=False;head=''
            with p.open('rb') as f:
                for text in codecs.iterdecode(iter(lambda:f.read(65536),b''),'utf-8-sig'):
                    if not head:head=text[:8192]
                    if '\ufffd' in text:bad=True
            if bad:errors.append(str(p)+': U+FFFD replacement character')
            if p.suffix=='.html' and 'charset=' in head.lower() and 'utf-8' not in head.lower() and 'utf8' not in head.lower():errors.append(str(p)+': missing UTF-8 declaration')
        except UnicodeError:errors.append(str(p)+': invalid UTF-8')
    if errors:raise ValueError('\n'.join(errors))
    print('UTF-8 verified:',count,'text files; binary files excluded')
if __name__=='__main__':check(Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve())
