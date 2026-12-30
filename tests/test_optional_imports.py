"""Core calculations must import without optional acquisition packages."""
import subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parent.parent
code="import sys;sys.path.insert(0,'backend');import build_latest_industry;from build_stock_identity_evidence import identity_name;assert identity_name('STABC-U')=='ABC';print('core imports: standard library only')"
subprocess.run([sys.executable,'-S','-c',code],cwd=root,check=True)
