"""Windowless scheduled entry; always capture the real Python worker's output."""
import subprocess,sys
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
    directory=ROOT/'update-logs';directory.mkdir(exist_ok=True)
    path=directory/('scheduled-'+datetime.now().strftime('%Y%m%dT%H%M%S')+'.log')
    python=Path(sys.executable).with_name('python.exe')
    with path.open('w',encoding='utf8') as log:
        result=subprocess.run([str(python),str(ROOT/'daily_incremental_update.py'),'--date','auto'],cwd=ROOT.parent,
            stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    return result.returncode
if __name__=='__main__':raise SystemExit(main())
