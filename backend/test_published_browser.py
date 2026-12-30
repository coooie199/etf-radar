"""Actual Chrome against published HTTPS assets, not local data scripts."""
import json,subprocess,requests
from pathlib import Path
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parent.parent;OUT=ROOT/'browser-check';OUT.mkdir(exist_ok=True)
URL='https://coooie199.github.io/etf-radar/'
def main():
    r=requests.get(URL+'real-radar.html',timeout=20);r.raise_for_status()
    html=r.content.decode('utf8').replace('<head>','<head><base href="'+URL+'">',1)
    check='''<script>setTimeout(()=>{const c={},errors=[];try{
const $=id=>document.getElementById(id),date=$('date'),last=date.value;
c.publishedAssets=!!window.ROLLING_RADAR&&!!window.LATEST_INDUSTRY;
c.defaultIndustry=!$('view-industry').hidden;c.industryRows=document.querySelectorAll('#disclosed-rows tr').length===31;
c.historyDates=date.options.length>=249;
document.querySelector('[data-main-view="index"]').click();c.indexView=!$('view-index').hidden;
document.querySelector('[data-main-view="etf"]').click();c.etfView=!$('view-etf').hidden;
date.value='0';date.dispatchEvent(new Event('change'));document.querySelector('[data-main-view="industry"]').click();
c.historicalIndustry=$('disclosed-coverage').textContent.includes('历史披露持仓估算');
date.value=last;date.dispatchEvent(new Event('change'));
const q=$('mapping-search');q.value='510300';q.dispatchEvent(new Event('input'));c.mappingSearch=$('mapping-rows').textContent.includes('510300');
c.ruleReport=$('attribution-facts').textContent.includes('贡献');
c.noLocalLinks=![...document.querySelectorAll('a')].some(a=>a.href.includes('127.0.0.1'));
c.downloads=!!document.querySelector('a[href*="latest-industry-results.csv"]');
}catch(e){errors.push(e.stack)}const p=document.createElement('pre');p.id='published-proof';p.textContent=JSON.stringify({checks:c,errors,date:window.LATEST_INDUSTRY?.as_of,complete:window.ROLLING_RADAR?.snapshots.at(-1).complete_groups});document.body.append(p)},1000)</script>'''
    page=OUT/'published-check.html';page.write_text(html.replace('</body>',check+'</body>'),encoding='utf8')
    proc=subprocess.run([r'C:\Program Files\Google\Chrome\Application\chrome.exe','--headless','--disable-gpu','--no-first-run',
        '--user-data-dir='+str(OUT/'published-profile'),'--virtual-time-budget=20000','--window-size=1366,1000','--dump-dom',page.as_uri()],capture_output=True,timeout=120)
    dom=proc.stdout.decode('utf8',errors='replace');(OUT/'published-dom.html').write_text(dom,encoding='utf8')
    proof=BeautifulSoup(dom,'html.parser').find(id='published-proof')
    if not proof:raise RuntimeError('No Chrome proof')
    data=json.loads(proof.text);data.update(url=URL,browser='Chrome with remote HTTPS assets',html_status=r.status_code)
    (ROOT/'backend/published-browser-verification.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    print(data);assert not data['errors'] and all(data['checks'].values())
if __name__=='__main__':main()
