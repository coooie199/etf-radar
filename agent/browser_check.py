"""Real Chrome read-only review workbench smoke test against running local service."""
import subprocess,json
from pathlib import Path
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'browser-check';OUT.mkdir(exist_ok=True)
source=(ROOT/'agent/ui/index.html').read_text(encoding='utf8')
# Serve the temporary page from the same origin so the API keeps its origin checks.
code='''<script>setTimeout(()=>{const checks={};try{
checks.loaded=document.getElementById('counts').textContent.includes('观察日');
checks.auditRows=document.querySelectorAll('#audit tr').length>0;
checks.noApprovalWithoutProposal=!document.querySelector('[data-confirm]');
document.querySelector('[data-tab="daily"]').click();checks.dailyTab=!document.getElementById('daily').hidden;
document.getElementById('draft').click();
setTimeout(()=>{checks.facts=document.querySelectorAll('#daily-results tbody tr').length>0;
checks.modelOff=document.getElementById('service').textContent.includes('不产生模型费用');
checks.allSectors=document.getElementById('analysis-sector').options.length===31;
const old=document.getElementById('sector-drivers').textContent;
document.getElementById('analysis-window').value='day';document.getElementById('analysis-window').dispatchEvent(new Event('change'));
checks.dayWindow=document.getElementById('sector-drivers').textContent!==old&&document.getElementById('sector-drivers').textContent.includes('当日');
checks.contributors=document.querySelectorAll('#sector-drivers tbody tr').length>0;
checks.modelDisabled=document.getElementById('model-draft').disabled;
checks.newsUnreviewed=document.getElementById('news-items').textContent.includes('待复核');
const publish=document.querySelector('[data-open-publish]');
if(publish){publish.click();checks.publishGate=!!document.querySelector('#analysis-drafts input[name="confirmation"]')}
const p=document.createElement('pre');p.id='proof';p.textContent=JSON.stringify(checks);document.body.append(p)},2000);
}catch(e){document.body.dataset.error=e.stack}},2500)</script>'''
target=ROOT/'agent/ui/browser-check.html';target.write_text(source.replace('</body>',code+'</body>'),encoding='utf8')
try:
    run=subprocess.run([r'C:\Program Files\Google\Chrome\Application\chrome.exe','--headless','--disable-gpu','--no-first-run',
        '--user-data-dir='+str(OUT/'agent-profile'),'--virtual-time-budget=18000','--window-size=1280,1000','--dump-dom',
        'http://127.0.0.1:8765/agent/ui/browser-check.html'],capture_output=True,timeout=60)
    dom=run.stdout.decode('utf8',errors='replace');(OUT/'agent-dom.html').write_text(dom,encoding='utf8')
    proof=BeautifulSoup(dom,'html.parser').find(id='proof')
    if not proof:raise RuntimeError('Chrome未产生交互证明')
    result=json.loads(proof.text);print(result);assert all(result.values())
    (ROOT/'agent-data/browser-verification.json').write_text(json.dumps(result,indent=2),encoding='utf8')
finally:target.unlink(missing_ok=True)
