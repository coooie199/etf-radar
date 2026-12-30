"""Archive a public context URL as unreviewed evidence; never approve automatically."""
import argparse
from pathlib import Path
from .core import Review
from .news import ingest
from .attribution import generate
def main():
    p=argparse.ArgumentParser();p.add_argument('--url',required=True);p.add_argument('--published-date',required=True)
    p.add_argument('--sectors',required=True);p.add_argument('--quote',required=True);args=p.parse_args()
    root=Path(__file__).resolve().parent.parent;generate(root);r=Review(root)
    old=next((v for v in r.all('news') if v['url']==args.url and v['published_date']==args.published_date),None)
    if old:print({'id':old['id'],'status':old['status'],'action':'existing'});return
    item=ingest(r,{'url':args.url,'published_date':args.published_date,'sectors':args.sectors.split(','),'quote':args.quote})
    print({'id':item['id'],'status':item['status'],'date_check':item['date_check']})
if __name__=='__main__':main()
