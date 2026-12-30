"""Real Chrome smoke test of latest-weight strategy; does not alter source data."""
import json,subprocess,sys
from pathlib import Path
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parent.parent
WIDTH=int(sys.argv[1]) if len(sys.argv)>1 else 1440
OUT=ROOT/'browser-check';OUT.mkdir(exist_ok=True)
html=(ROOT/'real-radar.html').read_text(encoding='utf8')
html=html.replace('<head>','<head><base href="'+ROOT.as_uri()+'/">',1)
script='''<script>
setTimeout(()=>{const checks={}, errors=[];try{
const $=id=>document.getElementById(id), day=$('date'), last=day.value;
checks.defaultIndustry=!$('view-industry').hidden&&$('view-index').hidden;
checks.fullReportReference=!!window.FULL_REPORT_HISTORY&&$('full-history-reference').textContent.includes('较旧持仓');
checks.attributionNumbers=$('attribution-facts').textContent.includes('可比样本')&&$('attribution-facts').textContent.includes('贡献');
checks.unpublishedCauseHidden=$('attribution-facts').textContent.includes('尚无与此数据版本对应的审核版原因');
const prior=$('pool-value').textContent;$('pool-day').value=0;$('pool-day').dispatchEvent(new Event('input'));
checks.poolHistory=prior!==$('pool-value').textContent;
$('net-ring').click();checks.direction=$('bar-side').selectedIndex===1;$('net-ring').click();
$('net-bars button'.split(' ')[0]).querySelector('button').click();checks.barDrill=!$('view-index').hidden;
document.querySelector('[data-main-view="industry"]').click();
const jump=document.querySelector('#overview [data-jump]');jump.click();
checks.overviewDrill=!$('view-index').hidden&&$('scope-title').textContent.includes(jump.dataset.jump)&&!!document.querySelector('[data-drill-index]');
document.querySelector('[data-main-view="industry"]').click();
checks.latestRows=document.querySelectorAll('#disclosed-rows tr').length===31;
checks.weightRows=document.querySelectorAll('#latest-weight-rows tr').length===window.LATEST_INDUSTRY.index_weight_details.length;
checks.bubbleTooltip=!!document.querySelector('#disclosed-chart circle title');
checks.industryHistoryLoaded=window.DISCLOSED_INDUSTRY_HISTORY.snapshots.length===day.options.length;
const curve=$('sector-timeline'),mid=new DOMPoint(525,90).matrixTransform(curve.getScreenCTM());
curve.dispatchEvent(new MouseEvent('mousemove',{clientX:mid.x,clientY:mid.y}));
checks.sectorHover=!!curve.dataset.hoverDate;
curve.dispatchEvent(new MouseEvent('click',{clientX:mid.x,clientY:mid.y}));
checks.sectorTimeline=Number(day.value)>0&&Number(day.value)<Number(last)&&$('disclosed-coverage').textContent.includes(day.selectedOptions[0].text);
day.value=last;day.dispatchEvent(new Event('change'));
checks.yearETFandIndex=window.ROLLING_RADAR.snapshots.length>240&&window.ROLLING_ETF_FLOWS.snapshots.length===window.ROLLING_RADAR.snapshots.length;
document.querySelector('#disclosed-rows [data-sector-pick]').click();
checks.industrySelection=$('scope-title').textContent.length>0;
$('drill-selected-indices').click();
checks.drillPath=$('scope-title').textContent.length>0&&!$('view-index').hidden;
const sectorAmount=[...document.querySelectorAll('#drill-breakdown-rows [data-sector-flow]')].reduce((a,r)=>a+Number(r.dataset.sectorFlow),0);
const indexButton=document.querySelector('[data-drill-index]');
checks.indexContribution=!!indexButton&&Number.isFinite(sectorAmount);
if(indexButton){indexButton.click();checks.etfDrill=!$('view-etf').hidden&&!!document.querySelector('[data-drill-fund]')}
$('scope-reset').click();
document.querySelector('[data-main-view="etf"]').click();checks.etfView=!$('view-etf').hidden;
document.querySelector('[data-main-view="industry"]').click();
day.value='0';day.dispatchEvent(new Event('change'));
checks.noBackfill=$('disclosed-coverage').textContent.includes('历史披露持仓估算')&&$('latest-weight-section').hidden&&document.querySelectorAll('#disclosed-rows tr').length===31;
document.querySelector('[data-sector-pick]').click();$('drill-selected-indices').click();
checks.historyDrill=!!document.querySelector('[data-drill-index]');
document.querySelector('[data-main-view="industry"]').click();
day.value=last;day.dispatchEvent(new Event('change'));
checks.latestRestored=document.querySelectorAll('#disclosed-rows tr').length===31;
for(const dayText of ['2026-10-15','2026-10-22']){
 day.value=String(window.ROLLING_RADAR.snapshots.findIndex(s=>s.as_of===dayText));day.dispatchEvent(new Event('change'));
 checks['reference_'+dayText]=!!$('sw-approx')&&document.querySelectorAll('#disclosed-chart circle').length===31&&$('disclosed-rows').textContent.includes('约');
 $('sw-approx').click();
 checks['strict_'+dayText]=document.querySelectorAll('#disclosed-chart circle').length===0&&!$('disclosed-rows').textContent.includes('约');
 $('sw-approx').click();
}
day.value=last;day.dispatchEvent(new Event('change'));
checks.mappingSearch=!!$('mapping-search');$('mapping-search').value='159709';$('mapping-search').dispatchEvent(new Event('input'));
checks.newMapping=$('mapping-rows').textContent.includes('399285');
window.scrollTo(0,$('scope-summary').offsetTop+300);
const summary=$('scope-summary').getBoundingClientRect();
checks.stickyWithinViewport=summary.left>=0&&summary.right<=document.documentElement.clientWidth+1;
checks.noPageHorizontalOverflow=document.documentElement.scrollWidth<=document.documentElement.clientWidth+1;
}catch(e){errors.push(e.stack)}
const p=document.createElement('pre');p.id='latest-browser-proof';p.textContent=JSON.stringify({checks,errors});document.body.append(p);
},1000);
</script>'''
target=OUT/'latest-strategy-check.html';target.write_text(html.replace('</body>',script+'</body>'),encoding='utf8')
run=subprocess.run([r'C:\Program Files\Google\Chrome\Application\chrome.exe','--headless','--disable-gpu','--no-first-run',
 '--user-data-dir='+str(OUT/'latest-strategy-profile'),'--virtual-time-budget=12000','--window-size='+str(WIDTH)+',1100',
 '--dump-dom',target.as_uri()],capture_output=True,timeout=60)
dom=run.stdout.decode('utf8',errors='replace');(OUT/'latest-strategy-dom.html').write_text(dom,encoding='utf8')
proof=BeautifulSoup(dom,'html.parser').find(id='latest-browser-proof')
if not proof:raise RuntimeError('Chrome produced no interaction proof: '+run.stderr.decode(errors='replace')[-1000:])
result=json.loads(proof.text);result['browser']='real headless Chrome';result['exit_code']=run.returncode;result['viewport_width']=WIDTH
(ROOT/'backend/latest-browser-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(result,ensure_ascii=False));assert not result['errors'] and all(result['checks'].values())
subprocess.run([r'C:\Program Files\Google\Chrome\Application\chrome.exe','--headless','--disable-gpu','--no-first-run',
 '--user-data-dir='+str(OUT/'latest-screenshot-profile'),'--virtual-time-budget=10000','--window-size='+str(WIDTH)+',1200',
 '--screenshot='+str(OUT/'latest-industry-desktop.png'),(ROOT/'real-radar.html').as_uri()],capture_output=True,timeout=45,check=True)
