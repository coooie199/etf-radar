"""Preserve dated industry evidence; daily cache refresh must not erase history."""
import json,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parent/'industry-exposure'
def main():
    saved=0
    for path in ROOT.glob('*.json'):
        data=json.loads(path.read_text(encoding='utf8'));observed=data.get('observed_at')
        if not observed:continue
        target=ROOT/'snapshots'/observed[:10]/path.name
        target.parent.mkdir(parents=True,exist_ok=True)
        if not target.exists():shutil.copy2(path,target);saved+=1
    print({'new_archived_files':saved})
if __name__=='__main__':main()
