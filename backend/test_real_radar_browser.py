"""Smoke-check the local radar page in headless Chrome."""
import subprocess
import sys
import os
import json
from bs4 import BeautifulSoup
from pathlib import Path

root = Path(__file__).resolve().parent.parent
if '--industry-only' in sys.argv:
    output=root/'browser-check'
    page=(output/'radar-interaction-check.html').read_text(encoding='utf8')
    page=page.replace('</head>','<style>header,main>nav,main>section:not(#disclosed-history-section),#two-view-status{display:none!important}</style></head>')
    target=output/'industry-view-check.html';target.write_text(page,encoding='utf8')
    run=subprocess.run([r'C:\Program Files\Google\Chrome\Application\chrome.exe','--headless','--disable-gpu','--no-first-run',
        '--user-data-dir='+str(output/'industry-profile-component'),'--run-all-compositor-stages-before-draw','--virtual-time-budget=12000','--window-size=1440,1100',
        '--screenshot='+str(output/'industry-history.png'),target.as_uri()],capture_output=True,timeout=40)
    if run.returncode:raise SystemExit(1)
    print({'industry_screenshot_bytes':(output/'industry-history.png').stat().st_size});raise SystemExit(0)
site_root=(root/'dist' if '--dist' in sys.argv else Path(os.environ.get('ETF_RADAR_SITE_DIR',str(root)))).resolve()
data=json.loads((root/'backend'/'rolling-radar-5d.json').read_text(encoding='utf8'))
etf=json.loads((root/'backend'/'rolling-etf-flows.json').read_text(encoding='utf8'))
views=json.loads((root/'backend'/'sector-crossborder-5d.json').read_text(encoding='utf8'))
latest=data['snapshots'][-1]['as_of']
default_index=max(i for i,s in enumerate(data['snapshots']) if any(g['complete'] for g in s['groups']))
expected_bubbles=sum(r[5] is not None for r in etf['snapshots'][default_index]['rows'])
expected_cross=len(views['snapshots'][default_index]['crossborder_active_codes'])
weighted=json.loads((root/'backend/weighted-industry-exposure.json').read_text(encoding='utf8'))
output=root/'browser-check';output.mkdir(exist_ok=True)
mapping=json.loads((root/'backend/etf-index-sector-ledger.json').read_text(encoding='utf8'))
qa_html=(site_root/'real-radar.html').read_text(encoding='utf8')
qa_html=qa_html.replace('<head>','<head><base href="'+site_root.as_uri()+'/">',1)
interaction='''<script>
const initialIndustryOk=!document.getElementById('view-industry').hidden&&document.getElementById('view-index').hidden&&document.getElementById('view-etf').hidden;
const mq=document.getElementById('mapping-search'),ms=document.getElementById('mapping-status');
mq.value='510300';mq.dispatchEvent(new Event('input'));
const searchOk=document.querySelectorAll('#mapping-rows tr').length===1&&document.getElementById('mapping-rows').textContent.includes('510300');
mq.value='513130';mq.dispatchEvent(new Event('input'));
const hsiOk=document.querySelectorAll('#mapping-rows tr').length===1&&document.getElementById('mapping-rows').textContent.includes('HSI:HSTECH')&&document.getElementById('mapping-rows').textContent.includes('已核实');
mq.value='513100';mq.dispatchEvent(new Event('input'));
const ndxOk=document.querySelectorAll('#mapping-rows tr').length===1&&document.getElementById('mapping-rows').textContent.includes('NASDAQ:NDX');
mq.value='518880';mq.dispatchEvent(new Event('input'));
const goldOk=document.getElementById('mapping-rows').textContent.includes('商品（不归申万行业）');
mq.value='no-such-etf-zzzz';mq.dispatchEvent(new Event('input'));
const emptyOk=document.getElementById('mapping-rows').textContent.includes('没有匹配');
mq.value='';ms.value='pending';ms.dispatchEvent(new Event('change'));
const filterOk=document.querySelectorAll('#mapping-rows tr').length===EXPECTED_PENDING;
const pendingReasonsOk=[...document.querySelectorAll('#mapping-rows tr')].every(r=>r.textContent.includes('待证原因：'));
ms.value='all';ms.dispatchEvent(new Event('change'));
const daySelect=document.getElementById('date'),latestChoice=daySelect.value;
daySelect.value='0';daySelect.dispatchEvent(new Event('change'));
const historicalOk=document.getElementById('sector-rows').textContent.includes('历史时点权重尚未归档');
const periodButton=document.querySelector('[data-industry-day]'),originalScroll=Element.prototype.scrollIntoView;
Element.prototype.scrollIntoView=function(){};periodButton.click();Element.prototype.scrollIntoView=originalScroll;
const periodOk=document.getElementById('sector-count').textContent.includes('报告期末持仓回溯')&&document.getElementById('industry-reconciliation').textContent.includes('文件披露');
daySelect.value=latestChoice;daySelect.dispatchEvent(new Event('change'));
const weightedOk=document.querySelectorAll('#sector-rows tr').length===31&&document.querySelectorAll('#disclosed-rows tr').length===31;
const disclosed=document.getElementById('disclosed-sector');
const oldCurve=document.getElementById('disclosed-chart').innerHTML;disclosed.selectedIndex=1;disclosed.dispatchEvent(new Event('change'));
const disclosedInteractionOk=document.getElementById('disclosed-chart').innerHTML!==oldCurve;disclosed.selectedIndex=0;disclosed.dispatchEvent(new Event('change'));

const mv=document.getElementById('mapping-view');mq.value='510300';mq.dispatchEvent(new Event('input'));mv.value='money';mv.dispatchEvent(new Event('change'));
const financeCells=document.querySelector('#mapping-rows tr').querySelectorAll('td');
const etfRow=window.ROLLING_ETF_FLOWS.snapshots[Number(daySelect.value)].rows.find(r=>r[0]==='510300');
const financeOk=financeCells.length===6&&Number(financeCells[3].textContent.replace(/,/g,''))===Number((etfRow[1]/1e8).toFixed(4));
document.querySelector('[data-mapping-open="510300"]').click();
const detailOk=document.getElementById('mapping-detail').textContent.includes('单只ETF')&&document.getElementById('mapping-detail').textContent.includes('不是该ETF的行业贡献');
daySelect.value=String(window.ROLLING_RADAR.snapshots.length-1);daySelect.dispatchEvent(new Event('change'));
const actualMissingCode=window.ROLLING_ETF_FLOWS.snapshots.at(-1).missing.find(r=>window.ETF_MAPPING_LEDGER.records.some(m=>m.etf_code===r[0]))?.[0];
if(actualMissingCode){mq.value=actualMissingCode;mq.dispatchEvent(new Event('input'))}
const missingMoneyOk=!!actualMissingCode&&document.querySelector('#mapping-rows tr td:nth-child(4)').textContent.startsWith('—');
daySelect.value=latestChoice;daySelect.dispatchEvent(new Event('change'));mv.value='mapping';mq.value='';mv.dispatchEvent(new Event('change'));
function moveOnPlot(svg,x,y){const p=svg.createSVGPoint();p.x=x;p.y=y;const c=p.matrixTransform(svg.getScreenCTM());svg.dispatchEvent(new MouseEvent('mousemove',{clientX:c.x,clientY:c.y,bubbles:true}))}
const sectorSvg=document.getElementById('disclosed-chart');moveOnPlot(sectorSvg,75,170);
const hoverStartOk=sectorSvg.dataset.hoverDate===window.DISCLOSED_INDUSTRY_HISTORY.snapshots[0].as_of&&!document.getElementById('trend-tooltip').hidden;
moveOnPlot(sectorSvg,925,170);
const hoverLatestOk=sectorSvg.dataset.hoverDate===window.DISCLOSED_INDUSTRY_HISTORY.snapshots.at(-1).as_of&&!document.getElementById('trend-tooltip').textContent.includes('资金输入缺失');
// Runtime-only missing fixture: restore immediately; no delivered data changes.
const fixtureRow=window.DISCLOSED_INDUSTRY_HISTORY.snapshots.at(-1).sector_rows.find(r=>r.label===disclosed.value),savedFlow=fixtureRow.flow_cny;
fixtureRow.flow_cny=null;daySelect.dispatchEvent(new Event('change'));moveOnPlot(sectorSvg,925,170);
const hoverGapOk=hoverLatestOk&&document.getElementById('trend-tooltip').textContent.includes('资金输入缺失')&&sectorSvg.querySelector('[data-trend-hover] circle').style.display==='none';
fixtureRow.flow_cny=savedFlow;daySelect.dispatchEvent(new Event('change'));
sectorSvg.dispatchEvent(new KeyboardEvent('keydown',{key:'Home',bubbles:true}));const keyOk=sectorSvg.dataset.hoverDate===window.DISCLOSED_INDUSTRY_HISTORY.snapshots[0].as_of;
sectorSvg.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));const escapeOk=document.getElementById('trend-tooltip').hidden;
document.querySelector('[data-main-view="index"]').click();
const indexSvg=document.getElementById('index-flow-history');moveOnPlot(indexSvg,930,125);
const indexHoverOk=indexSvg.dataset.hoverDate===window.ROLLING_RADAR.snapshots[Number(daySelect.value)].as_of&&document.getElementById('trend-tooltip').textContent.includes('五日净申赎');
indexSvg.dispatchEvent(new MouseEvent('mouseleave'));
document.querySelector('[data-main-view="industry"]').click();
document.querySelector('[data-heat-sector="电子"]').click();
const sameDate=daySelect.value===latestChoice;
document.getElementById('drill-selected-indices').click();
const groupRows=[...document.querySelectorAll('[data-drill-group]')],expectedSector=window.DISCLOSED_INDUSTRY_HISTORY.snapshots[Number(daySelect.value)].sector_rows.find(r=>r.label==='电子');
const partitionOk=Math.abs(groupRows.reduce((sum,r)=>sum+Number(r.dataset.sectorFlow),0)-Number(expectedSector.flow_cny))<.01;
const scopeIndustryOk=document.getElementById('scope-title').textContent.includes('电子')&&document.getElementById('scope-counts').textContent.includes(expectedSector.etf_count+'只')&&Number(document.querySelector('#scope-metrics strong').textContent.replace(/,/g,'').replace('亿元',''))===Number((Number(expectedSector.flow_cny)/1e8).toFixed(4));
const drillIndexOk=!document.getElementById('view-index').hidden&&document.getElementById('view-breadcrumb').textContent.includes('电子');
const chosenGroup=groupRows.find(r=>r.dataset.drillGroup!=='__unmapped'),groupFlow=Number(chosenGroup.dataset.sectorFlow);
chosenGroup.querySelector('[data-drill-index]').click();
const fundRows=[...document.querySelectorAll('[data-drill-fund]')],fundCodes=fundRows.map(r=>r.dataset.drillFund);
const drillFundOk=!document.getElementById('view-etf').hidden&&fundCodes.length===new Set(fundCodes).size&&Math.abs(fundRows.reduce((sum,r)=>sum+Number(r.dataset.sectorFlow),0)-groupFlow)<.01;
const scopeFundOk=document.getElementById('scope-title').textContent.includes('电子')&&document.querySelectorAll('#scope-metrics strong')[2].textContent===fundCodes.length+'只';
daySelect.value=String(window.ROLLING_RADAR.snapshots.length-1);daySelect.dispatchEvent(new Event('change'));
const fixtureDrill=window.INDUSTRY_DRILLDOWN.snapshots.at(-1),savedFunds=fixtureDrill.funds;
fixtureDrill.funds=[];daySelect.value='0';daySelect.dispatchEvent(new Event('change'));
daySelect.value=String(window.ROLLING_RADAR.snapshots.length-1);daySelect.dispatchEvent(new Event('change'));
const drillGapOk=document.getElementById('drill-scope-note').textContent.includes('不可按零处理')&&!document.getElementById('drill-scope-note').textContent.includes('合计+0.0000');
fixtureDrill.funds=savedFunds;daySelect.value='0';daySelect.dispatchEvent(new Event('change'));
daySelect.value=latestChoice;daySelect.dispatchEvent(new Event('change'));
document.querySelector('[data-main-view="etf"]').click();
const independentEtfOk=document.querySelectorAll('#etf-rows tr').length===window.ROLLING_ETF_FLOWS.snapshots[Number(daySelect.value)].rows.length;
document.querySelector('[data-main-view="index"]').click();
const independentIndexOk=document.querySelectorAll('#rows tr').length===window.ROLLING_RADAR.snapshots[Number(daySelect.value)].groups.filter(g=>g.complete).length;
document.querySelector('[data-main-view="industry"]').click();
const subplotsOk=!!document.querySelector('#industry-rate-chart path')&&document.querySelectorAll('[data-heat-sector]').length===31;
document.getElementById('scope-sector').value='银行';document.getElementById('scope-sector').dispatchEvent(new Event('change'));
const quickSectorOk=document.getElementById('scope-title').textContent==='银行';
document.getElementById('scope-back').click();const backSectorOk=!document.getElementById('view-industry').hidden&&document.getElementById('scope-title').textContent==='银行';
document.getElementById('scope-reset').click();
const eventMonitorOk=document.getElementById('event-monitor-count').textContent.includes('公告检查')&&document.querySelectorAll('#event-monitor-rows tr').length>0;
const scopeProof=document.createElement('div');scopeProof.id='scope-context-proof';scopeProof.dataset.passed=String(scopeIndustryOk&&scopeFundOk&&quickSectorOk&&backSectorOk&&eventMonitorOk);scopeProof.textContent=JSON.stringify({scopeIndustryOk,scopeFundOk,quickSectorOk,backSectorOk,eventMonitorOk});document.body.appendChild(scopeProof);
const navigationProof=document.createElement('div');navigationProof.id='three-view-proof';navigationProof.dataset.passed=String(initialIndustryOk&&sameDate&&partitionOk&&drillIndexOk&&drillFundOk&&drillGapOk&&independentEtfOk&&independentIndexOk&&subplotsOk);navigationProof.textContent=JSON.stringify({initialIndustryOk,sameDate,partitionOk,drillIndexOk,drillFundOk,drillGapOk,independentEtfOk,independentIndexOk,subplotsOk});document.body.appendChild(navigationProof);

const extraProof=document.createElement('div');extraProof.id='finance-hover-proof';extraProof.dataset.passed=String(financeOk&&detailOk&&missingMoneyOk&&hoverStartOk&&hoverGapOk&&keyOk&&escapeOk&&indexHoverOk);extraProof.textContent=JSON.stringify({financeOk,detailOk,missingMoneyOk,hoverStartOk,hoverGapOk,keyOk,escapeOk,indexHoverOk});document.body.appendChild(extraProof);
window.scrollTo({top:0,left:0,behavior:'instant'});
const proof=document.createElement('div');proof.id='mapping-interaction-proof';proof.dataset.passed=String(searchOk&&hsiOk&&ndxOk&&goldOk&&emptyOk&&filterOk&&pendingReasonsOk&&historicalOk&&periodOk&&weightedOk&&disclosedInteractionOk);document.body.appendChild(proof);
</script>'''.replace('EXPECTED_PENDING',str(mapping['status_counts'].get('pending',0)))
qa_html=qa_html.replace('</body>',interaction+'</body>')
qa_path=output/'radar-interaction-check.html';qa_path.write_text(qa_html,encoding='utf8')
cmd = [r'C:\Program Files\Google\Chrome\Application\chrome.exe', '--headless',
       '--disable-gpu', '--no-first-run', '--user-data-dir=' + str(output / 'radar-profile-test-current'),
       '--virtual-time-budget=12000', '--dump-dom', qa_path.as_uri()]
result = subprocess.run(cmd, capture_output=True, timeout=40)
html = result.stdout.decode('utf-8', errors='replace')
if result.returncode or not html.strip():
    print({'chrome_exit_code':result.returncode,'stderr':result.stderr.decode('utf8',errors='replace')[-1500:]})
    raise SystemExit('Chrome did not produce a document')
dom=BeautifulSoup(html,'html.parser')
sw_path=root/'backend'/'sw-industry-exposure.json'
sw=json.loads(sw_path.read_text(encoding='utf8')) if sw_path.exists() else None
checks = {'latest_date': latest in html,
          'list_rows': html.count('data-open=') > 0,
          'etf_bubbles': html.count('data-etf-code="') >= expected_bubbles,
          'sector_rows':len(dom.select('#sector-rows tr'))==31,
          'weighted_main_view': '纳入' in dom.select_one('#disclosed-coverage').get_text(),
          'sector_missing_rows': '待映射或输入待齐' not in dom.select_one('#sector-rows').get_text(),
          'crossborder_count': f'当前归类 {expected_cross} 只' in html,
          'attribution': '规则生成的数字摘要' in html,
          'page_loaded': '指数列表' in html}
checks['index_history_curve']=dom.select_one('#index-flow-history path') is not None
ledger=json.loads((root/'backend/etf-index-sector-ledger.json').read_text(encoding='utf8'))
checks['mapping_rows']=len(dom.select('#mapping-rows tr'))==ledger['count']
checks['mapping_search']=dom.select_one('#mapping-search') is not None
checks['mapping_status_filter']=len(dom.select('#mapping-status option'))==5
proof=dom.select_one('#mapping-interaction-proof')
checks['mapping_search_filter_interactions']=proof is not None and proof.get('data-passed')=='true'
if sw:
    checks['sw_weight_rows']=len(dom.select('#sw-exposure-rows tr'))==len(sw['records'])
    checks['weighted_unknown_rows']=len(dom.select('#industry-unknown-rows tr'))>=1
    checks['no_threshold_tag']= '达到60%项目阈值' not in html
checks['historical_period_rows']=len(dom.select('#industry-history-rows tr'))==len(json.loads((root/'backend/historical-report-industry.json').read_text(encoding='utf8'))['snapshots'])
checks['daily_readiness_visible']='逐日权重就绪：' in dom.select_one('#industry-history-count').get_text()
checks['source_access_rows']=len(dom.select('#source-access-rows tr'))==len(json.loads((root/'backend/data-source-access-plan.json').read_text(encoding='utf8'))['sources'])
checks['disclosed_sector_rows']=len(dom.select('#disclosed-rows tr'))==31
checks['archive_weight_rows']=len(dom.select('#archive-weight-rows tr'))==json.loads((root/'backend/archive-weight-coverage.json').read_text(encoding='utf8'))['index_count']
checks['primary_order']=dom.select_one('#radar-views > div').get('id')=='view-industry'
checks['industry_returns_column']=all(len(row.select('td'))==6 for row in dom.select('#disclosed-rows tr'))
checks['disclosed_curve']=dom.select_one('#disclosed-chart path') is not None
checks['crossborder_four_metrics']=len(dom.select('#crossborder-rows tr')[0].select('td'))==11
checks['source_access_requirements']=str(json.loads((root/'backend/data-source-access-plan.json').read_text(encoding='utf8'))['requirements']['required_date_count']) in dom.select_one('#source-access-requirements').get_text()
checks['finance_and_hover_interactions']=dom.select_one('#finance-hover-proof').get('data-passed')=='true'
checks['three_view_navigation_and_conservation']=dom.select_one('#three-view-proof') is not None and dom.select_one('#three-view-proof').get('data-passed')=='true'
checks['scope_context_counts_amounts_and_quick_navigation']=dom.select_one('#scope-context-proof') is not None and dom.select_one('#scope-context-proof').get('data-passed')=='true'
print({'exit': result.returncode, 'html_bytes': len(html), **checks})
(output/'interaction-verification.json').write_text(json.dumps({'chrome_exit_code':result.returncode,'checks':checks,'interaction_details':dom.select_one('#finance-hover-proof').get_text() if dom.select_one('#finance-hover-proof') else None,'navigation_details':dom.select_one('#three-view-proof').get_text() if dom.select_one('#three-view-proof') else None},ensure_ascii=False,indent=2),encoding='utf8')
if result.returncode or not all(checks.values()):
    print(dom.select_one('#finance-hover-proof'))
    print(dom.select_one('#three-view-proof'))
    print(result.stderr.decode('utf-8', errors='replace')[-800:])
    raise SystemExit(1)
shot = output / 'real-radar.png'
screen_cmd = cmd[:]
screen_cmd.remove('--dump-dom')
screen_cmd.insert(-1, '--window-size=1440,1100')
screen_cmd.insert(-1, '--screenshot=' + str(shot))
screen = subprocess.run(screen_cmd, capture_output=True, timeout=40)
print({'screenshot': str(shot), 'bytes': shot.stat().st_size if shot.exists() else 0})
if screen.returncode or not shot.exists():
    raise SystemExit(1)

# Capture the new reference panel in a real viewport as well as the core chart.
reference_cmd=screen_cmd[:]
reference_cmd=[('--screenshot='+str(output/'industry-history.png')) if arg.startswith('--screenshot=') else arg for arg in reference_cmd]
reference_cmd[-1]+='#disclosed-history-section'
reference=subprocess.run(reference_cmd,capture_output=True,timeout=40)
if reference.returncode or not (output/'industry-history.png').exists():raise SystemExit(1)
