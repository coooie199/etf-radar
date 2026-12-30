/* Lazy JSON adapter for the existing verified financial renderer. */
(() => {
 'use strict';
 const cache=new Map(),active=new Set(),histories=new Map();let manifest;
 const base=new URL('./',document.baseURI),node=()=>document.getElementById('load-state');
 function state(text,bad=false){const n=node();if(n){n.hidden=false;n.textContent=text;n.style.color=bad?'#8a4128':''}}
 function error(e){state('加载失败：'+(e.message||e)+'。可重试，已显示的数据保留。',true);const b=document.createElement('button');b.textContent='重试';b.onclick=()=>window.RADAR_RETRY?window.RADAR_RETRY():location.reload();node()?.append(' ',b)}
 async function json(path){
  if(cache.has(path))return cache.get(path);
  const p=(async()=>{let last;for(let attempt=0;attempt<3;attempt++){
   const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),18000);
   try{const u=new URL(path,base);if(manifest)u.searchParams.set('v',manifest.version);
    const r=await fetch(u,{signal:controller.signal,cache:/\/(manifest|DAILY_UPDATE_STATUS)\.json$/.test(path)?'no-store':'default'});
    if(!r.ok)throw Error('HTTP '+r.status+' '+path);return await r.json();
   }catch(e){last=e;if(attempt<2)await new Promise(resolve=>setTimeout(resolve,400*(attempt+1)))}finally{clearTimeout(timer)}
  }throw last})().catch(e=>{cache.delete(path);throw e});cache.set(path,p);return p;
 }
 async function module(name){
  if(window[name]&&loaded.has(name))return window[name];
  const value=await json('data/public/'+manifest.modules[name]);window[name]=value;loaded.add(name);return value;
 }
 const loaded=new Set(),loadedDates=new Set();
 async function dateData(name,i){
  const day=manifest.dates[i].as_of,key=name+':'+day;if(loadedDates.has(key))return;
  const file=manifest.snapshots[name];if(!file)return;
  const value=await json('data/public/'+file.replace('{day}',day));
  window[name].snapshots[i]=value;loadedDates.add(key);
 }
 async function metadata(name){
  const flag='meta:'+name;if(loaded.has(flag))return;
  Object.assign(window[name],await json('data/public/metadata/'+name+'.json'));loaded.add(flag);
 }
 async function prepare(view,i){
  state('正在加载 '+manifest.dates[i].as_of+' 的'+({industry:'行业',index:'指数',etf:'ETF'}[view.view]||'资金')+'数据…');
  const tasks=[];
  if(view.view==='industry'&&i!==manifest.dates.length-1)tasks.push(dateData('DISCLOSED_INDUSTRY_HISTORY',i));
  if(view.view==='index'||view.sector||active.has('mapping'))tasks.push(dateData('ROLLING_RADAR',i));
  if(view.view==='etf'||view.sector||active.has('mapping'))tasks.push(metadata('ROLLING_ETF_FLOWS'),dateData('ROLLING_ETF_FLOWS',i));
  if(view.view==='index'||view.sector)tasks.push(module('INDEX_INDUSTRY_HISTORY'));
  if(view.sector){
   tasks.push(mapping());
   if(i===manifest.dates.length-1)tasks.push(dateData('INDUSTRY_DRILLDOWN',i),weights());
   else tasks.push(dateData('PAST_EDGES',i));
  }
  if(active.has('cross'))tasks.push(metadata('SECTOR_CROSSBORDER'),dateData('SECTOR_CROSSBORDER',i));
  if(active.has('attribution'))tasks.push(dateData('DAILY_ATTRIBUTION',i));
  if(active.has('full'))tasks.push(dateData('FULL_REPORT_HISTORY',i));
  await Promise.all(tasks);
 }
 async function mapping(){active.add('mapping');await module('ETF_MAPPING_LEDGER')}
 async function weights(){const all=await module('LATEST_INDUSTRY');window.LATEST_INDUSTRY=all;active.add('weights')}
 async function indexHistory(g){const key=g.index_provider+':'+g.index_code;if(!histories.has(key))histories.set(key,await json('data/public/indices/'+key.replace(':','_')+'.json'))}
 function observe(callbacks){
  const slots={mapping:'mapping-section',cross:'crossborder-section',attribution:'attribution-section',events:'event-monitor-section',sw:'sw-exposure-section',source:'source-access-section'};
  const io=new IntersectionObserver(entries=>{for(const entry of entries){if(!entry.isIntersecting)continue;io.unobserve(entry.target);const key=entry.target.dataset.lazyModule;
   activate(key).then(()=>callbacks[key]?.()).catch(error)}},{rootMargin:'0px'});
  async function activate(key){const i=+document.getElementById('date').value;
   if(key==='mapping'){await mapping();await prepare({view:'industry'},i)}
   if(key==='cross'){await metadata('SECTOR_CROSSBORDER');await dateData('SECTOR_CROSSBORDER',i)}
   if(key==='attribution'){await module('AGENT_ATTRIBUTION');await module('PUBLISHED_ATTRIBUTION');await dateData('DAILY_ATTRIBUTION',i)}
   if(key==='events')await module('EVENT_MONITOR');
   if(key==='sw')await module('SW_EXPOSURE');
   if(key==='source'){await module('DATA_SOURCE_ACCESS_PLAN');await module('ARCHIVE_WEIGHT_COVERAGE')}
   active.add(key);ready();
  }
  for(const [key,id] of Object.entries(slots)){
   const target=document.getElementById(id);if(!target||target.hidden)continue;
   target.dataset.lazyModule=key;
   // Audit details wait for an explicit expansion, including the close-to-fold summary.
   const details=target.querySelector('details');
   if(details)details.addEventListener('toggle',()=>{if(details.open)activate(key).then(()=>callbacks[key]?.()).catch(error)});
   else io.observe(target);
  }
  const weightsBox=document.getElementById('latest-weight-section');weightsBox?.addEventListener('toggle',()=>{if(weightsBox.open)weights().then(()=>callbacks.weights?.()).catch(error)});
  const industry=document.getElementById('disclosed-history-section');
  industry.insertAdjacentHTML('afterend','<section class="list-section"><button class="lazy-trigger" id="load-full-reference">加载历史完整报告参考估算</button></section>');
  document.getElementById('load-full-reference').onclick=async()=>{try{await dateData('FULL_REPORT_HISTORY',+document.getElementById('date').value);active.add('full');callbacks.full?.()}catch(e){error(e)}};
 }
 function ready(){const n=node();if(n){n.textContent='数据已加载';n.hidden=true}document.documentElement.dataset.radarReady='true'}
 window.RADAR_LOADER={json,module,prepare,mapping,weights,indexHistory,history:g=>histories.get(g.index_provider+':'+g.index_code)||[],
  active,observe,error,ready,trends:async()=>{window.RADAR_TRENDS=await json('data/public/industry-trends.json')}};
 async function boot(){
  manifest=await json('data/public/manifest.json');window.RADAR_BOOT=manifest;
  const dates=manifest.dates;const blank=()=>dates.map(d=>({...d,groups:[],rows:[],missing:[],crossborder_rows:[],crossborder_active_codes:[],sector_rows:[],funds:[],facts:[],caution:''}));
  window.ROLLING_RADAR={snapshots:blank(),audit_summary:manifest.audit_summary};
  window.ROLLING_ETF_FLOWS={snapshots:blank(),meta:{}};
  window.SECTOR_CROSSBORDER={snapshots:blank(),crossborder_meta:{},sector_taxonomy:manifest.sector_taxonomy};
  window.DAILY_ATTRIBUTION={snapshots:blank()};
  window.DISCLOSED_INDUSTRY_HISTORY={snapshots:blank()};
  window.FULL_REPORT_HISTORY={snapshots:dates.map(d=>({as_of:'pending:'+d.as_of}))};
  window.INDUSTRY_DRILLDOWN={sectors:manifest.sector_taxonomy,snapshots:blank()};
  window.PAST_EDGES={sectors:manifest.sector_taxonomy,snapshots:blank()};
  const latest=await json('data/public/latest.json');window.LATEST_INDUSTRY=latest;
  await Promise.all(['DAILY_UPDATE_STATUS','MARKET_COMPLETION'].map(module));
  const script=document.createElement('script');script.src=new URL('frontend/radar.js',base);script.onerror=()=>error(Error('图表程序加载失败'));document.body.append(script);
 }
 boot().catch(error);
})();
