"""One-time migration of the proven renderer. Never changes monetary formulas."""
from pathlib import Path
import re
ROOT=Path(__file__).resolve().parent.parent
def main():
    folder=ROOT/'frontend';folder.mkdir(exist_ok=True)
    source=(ROOT/'real-radar.js').read_text(encoding='utf8')
    source=source.replace("let useReference=true;","let useReference=true;\n  const loader=window.RADAR_LOADER;\n  const pagerState={};\n  let renderRequest=0;")
    source=re.sub(r'const points=etfData\.snapshots\.filter.*?\}\)\);','const points=window.RADAR_BOOT.dashboard_trend;',source,count=1,flags=re.S)
    source=source.replace('function renderMappings(){','async function renderMappings(){\n    if(!window.ETF_MAPPING_LEDGER){await loader.mapping();}\n    if($(\'mapping-view\').value===\'money\')await loader.prepare({view:\'etf\'},Number(date.value));')
    source=source.replace("$('mapping-rows').innerHTML=rows.map(r=>{","$('mapping-rows').innerHTML=paginate(rows,'mapping',renderMappings).map(r=>{")
    source=source.replace("$('etf-rows').innerHTML=rows.map(r=>{","$('etf-rows').innerHTML=paginate(rows,'etf',renderEtfs).map(r=>{")
    source=source.replace("$('rows').innerHTML=sorted.map(g=>", "$('rows').innerHTML=paginate(sorted,'index',()=>list(current)).map(g=>")
    source=source.replace("function select(g,scroll=true){","async function select(g,scroll=true){await loader.indexHistory(g);selectLoaded(g,scroll)}\n  function selectLoaded(g,scroll=true){")
    source=re.sub(r'const history=data\.snapshots\.slice\(0,Number\(date\.value\)\+1\)\.map\(s=>\(\{date:s\.as_of,group:s\.groups\.find\(r=>r\.index_code===g\.index_code&&r\.index_provider===g\.index_provider\)\}\)\);',"const history=loader.history(g).filter(s=>s.date<=data.snapshots[Number(date.value)].as_of);",source)
    start=source.index('const series=window.DISCLOSED_INDUSTRY_HISTORY?.snapshots;',source.index('function sectorTimeline'))
    end=source.index('    const max=Math.max',start)
    source=source[:start]+'''const points=window.RADAR_TRENDS?.[label];
    if(!points?.length){loader.trends().then(()=>sectorTimeline(label,day)).catch(loader.error);return}
    let chart=$('sector-timeline');
    if(!chart){$('industry-heatmap').insertAdjacentHTML('afterend','<h3 id="timeline-title"></h3><p>历史披露持仓估算，点击曲线切换观察日。</p><svg id="sector-timeline" viewBox="0 0 1000 200" style="min-height:0"></svg>');chart=$('sector-timeline')}
''' +source[end:]
    # Trend is below the main figure and must not fetch before the first screen has painted.
    source=source.replace('sectorTimeline(label,current.as_of);',"if(loader.trendRequested)sectorTimeline(label,current.as_of);else{let b=$('load-sector-trend');if(!b){$('industry-heatmap').insertAdjacentHTML('afterend','<button id=\"load-sector-trend\">加载一年行业趋势</button>');b=$('load-sector-trend')}b.onclick=()=>{loader.trendRequested=true;sectorTimeline(label,current.as_of);b.hidden=true}}")
    source=source.replace('function render(){const s=', '''async function render(){
    const request=++renderRequest;
    try{await loader.prepare(viewState,Number(date.value));if(request!==renderRequest)return;
      renderLoaded();loader.ready();
    }catch(e){loader.error(e)}
  }
  function renderLoaded(){const s=''',1)
    old='chart(groups);list(groups);renderEtfs();renderViews();renderAttribution();renderSwExposure();renderWeightedIndustry();renderDisclosedHistory();renderSourceAccess();renderMappings();renderNavigation();renderEventMonitor();'
    source=source.replace(old,"if(viewState.view==='index'){chart(groups);list(groups)}else if(viewState.view==='etf'){renderEtfs()}else{renderDisclosedHistory()}\n    renderNavigation();\n    if(loader.active.has('cross'))renderViews();if(loader.active.has('mapping'))renderMappings();if(loader.active.has('attribution'))renderAttribution();if(loader.active.has('events'))renderEventMonitor();")
    source=source.replace('if(chosen)select(chosen,false);',"if(viewState.view==='index'&&chosen)select(chosen,false);")
    # Cross-border labels become available only after the metadata has loaded.
    source=source.replace('function renderViews(){',"function renderViews(){\n    if($('crossborder-filter').options.length<2){const labels=[...new Set(Object.values(viewsData.crossborder_meta).map(m=>m.label))];labels.forEach(l=>$('crossborder-filter').add(new Option(l,l)))}")
    source=source.replace('  render();\n})();', '''  loader.observe({mapping:renderMappings,cross:renderViews,attribution:renderAttribution,events:renderEventMonitor,full:()=>renderDisclosedHistory(),weights:()=>renderDisclosedHistory(),source:renderSourceAccess,sw:renderSwExposure});
  render();
})();''')
    insert=source.index('  async function renderMappings')
    source=source[:insert]+'''  function paginate(rows,key,refresh){
    const n=50,signature=rows.map(r=>r.etf_code||r.index_code||r[0]).join('|');
    if(pagerState[key]?.signature!==signature)pagerState[key]={page:0,signature};
    const state=pagerState[key],pages=Math.max(1,Math.ceil(rows.length/n));state.page=Math.min(state.page,pages-1);
    let nav=$('pager-'+key);if(!nav){const tbody=$(key==='mapping'?'mapping-rows':key==='etf'?'etf-rows':'rows');tbody.closest('.table-wrap').insertAdjacentHTML('afterend','<div class="pagination" id="pager-'+key+'"></div>');nav=$('pager-'+key)}
    nav.innerHTML='<button '+(state.page?'':'disabled')+'>上一页</button> <span>第 '+(state.page+1)+' / '+pages+' 页，共 '+rows.length+' 条</span> <button '+(state.page<pages-1?'':'disabled')+'>下一页</button>';
    const bs=nav.querySelectorAll('button');bs[0].onclick=()=>{state.page--;refresh()};bs[1].onclick=()=>{state.page++;refresh()};
    return rows.slice(state.page*n,(state.page+1)*n);
  }
''' +source[insert:]
    source=re.sub(r'href="http://127\.0\.0\.1:8765/[^\"]*"','href="docs/ONLINE_VERSION.md"',source)
    (folder/'radar.js').write_text(source,encoding='utf8')
    html=(ROOT/'real-radar.html').read_text(encoding='utf8')
    html=re.sub(r'<script[^>]*>.*?</script>','',html,flags=re.S)
    html=html.replace('href="real-radar.css"','href="frontend/radar.css"')
    html=re.sub(r'href="http://127\.0\.0\.1:8765/[^\"]*"','href="docs/ONLINE_VERSION.md"',html)
    html=html.replace('</body>','<script src="frontend/loader.js" defer></script></body>')
    html=html.replace('<main>','<main><div id="load-state" role="status">正在加载最新行业数据…</div>')
    (folder/'index.html').write_text(html,encoding='utf8')
    css=(ROOT/'real-radar.css').read_text(encoding='utf8')+'\n#load-state{padding:10px;background:#edf1e9;position:sticky;top:0;z-index:30}.pagination{display:flex;align-items:center;gap:12px;margin:12px 0}.pagination button{padding:7px;border:1px solid #ccc;background:white;cursor:pointer} .lazy-trigger{padding:10px;margin:12px 0}@media(max-width:600px){svg text{font-size:21px}.industry-small-multiples svg{max-height:none} .scope-summary{position:static}main{padding:18px 12px}.site-header{flex-wrap:wrap}.status-stack{max-width:100%}.overview-plots{display:block}.overview-plots>div{margin:20px 0}}\n'
    (folder/'radar.css').write_text(css,encoding='utf8')
    print('Created maintainable frontend sources; legacy offline files retained')
if __name__=='__main__':main()
