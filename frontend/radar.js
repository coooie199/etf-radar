(() => {
  'use strict';
  const data = window.ROLLING_RADAR;
  const etfData = window.ROLLING_ETF_FLOWS;
  const viewsData = window.SECTOR_CROSSBORDER;
  const attributionData = window.DAILY_ATTRIBUTION;
  const updateStatus = window.DAILY_UPDATE_STATUS;
  const quotes=window.MARKET_COMPLETION;
  let useReference=true;
  const loader=window.RADAR_LOADER;
  window.RADAR_RETRY=()=>render();
  const pagerState={};
  let renderRequest=0;
  const $ = id => document.getElementById(id);
  if (!data || !Array.isArray(data.snapshots) || !data.snapshots.length) {
    document.body.textContent = '历史数据文件未载入。请运行 python backend/build_rolling_radar.py。';
    return;
  }
  if (!etfData || etfData.snapshots.length !== data.snapshots.length || etfData.snapshots.at(-1).as_of !== data.snapshots.at(-1).as_of) {
    document.body.textContent = 'ETF 资金数据与指数雷达日期不一致，请重新生成数据文件。';
    return;
  }
  if (!viewsData || viewsData.snapshots.length !== data.snapshots.length || viewsData.snapshots.at(-1).as_of !== data.snapshots.at(-1).as_of) {
    document.body.textContent = '行业与跨境数据日期不一致，请重新生成数据文件。';
    return;
  }
  if (!attributionData || attributionData.snapshots.length !== data.snapshots.length || attributionData.snapshots.at(-1).as_of !== data.snapshots.at(-1).as_of) {
    document.body.textContent = '每日摘要与雷达日期不一致，请重新生成数据文件。';
    return;
  }
  const date = $('date'), kind = $('kind'), quadrant = $('quadrant'), only = $('complete'), search = $('search');
  const cls = {Sector:'中证行业',Thematic:'中证主题',Size:'中证规模',Strategy:'中证策略',Composite:'中证综合',Style:'中证风格',CNI:'国证待归类'};
  const reasons = {index_endpoint_missing:'指数端点缺失',known_index_change:'已知指数变更跨窗口',share_or_nav_missing:'份额或净值缺失',split_unverified:'折算未核实'};
  let sortKey = 'flow', descending = true, selected = null, etfSelected = null, current = [], mappingSelected = null;
  const safe = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const fmt = (n,d=2) => n == null ? '—' : Number(n).toLocaleString('zh-CN',{minimumFractionDigits:d,maximumFractionDigits:d});
  const signed = (n,d=2) => n == null ? '—' : `${n>0?'+':''}${fmt(n,d)}`;
  const quadrantOf = g => !g.complete || g.index_return_pct == null || g.flow_ratio_pct == null ? '数据待齐' :
    g.index_return_pct >= 0 ? (g.flow_ratio_pct >= 0 ? '趋势确认':'获利了结') : (g.flow_ratio_pct >= 0 ? '逆势加仓':'趋势瓦解');
  const color = n => n == null ? '' : n >= 0 ? 'positive':'negative';
  function overview(d){
    if(!d)return;
    const rows=d.sector_rows.filter(r=>r.flow_cny!=null).sort((a,b)=>b.flow_cny-a.flow_cny);
    const up=rows.filter(r=>r.flow_cny>0),down=rows.filter(r=>r.flow_cny<0).reverse();
    const total=a=>a.reduce((v,r)=>v+Number(r.flow_cny),0),pos=total(up),neg=total(down);
    const money=v=>signed(Number(v)/1e8,2)+' 亿';
    const rank=(a,title)=>'<div><b>'+title+' · '+a.length+' 个行业</b>'+a.slice(0,3).map(r=>`<button data-jump="${safe(r.label)}">${safe(r.label)} <strong>${money(r.flow_cny)} ↗</strong></button>`).join('')+'</div>';
    const panel=document.createElement('section');panel.id='overview';
    panel.innerHTML=`<small>最新五日 · ${d.dates[1]} — ${d.as_of}　独立于下方历史日期</small><h2>境内 ETF 资金总览</h2>
      <div class="overview-grid"><div>完整样本净申赎（元）<h2>${money(d.input_flow_cny)}</h2>已分配 ${money(d.allocated_sector_flow_cny)}<br>未分配含尾差 ${money(d.unknown_flow_cny)}</div>
      ${rank(up,'净流入居前')}${rank(down,'净流出居前')}</div>
      <div class="balance"><i style="width:${pos-neg?100*pos/(pos-neg):0}%"></i></div>
      <div class="balance-label"><span>正向行业合计 ${money(pos)}</span><span>负向行业合计 ${money(neg)}</span></div>
      <small>按行业净额绝对值显示占比 · ${d.included_etf_count} 只资金可算，${d.weighted_etf_count} 只按指数权重估算 · 权重日期 ${d.weight_date_range.join(' / ')} · 无法识别账户间资金转移</small>`;
    const points=window.RADAR_BOOT.dashboard_trend;
    panel.insertAdjacentHTML('beforeend',`<div class="overview-plots"><div><b>行业净额构成</b>
      <button id="net-ring" aria-label="切换查看正向或负向行业" style="--share:${pos-neg?100*pos/(pos-neg):0}%"><span></span></button>
      <small>点击圆环切换方向 · 未分配金额除外</small></div>
      <div><b>行业敞口排名</b> <select id="bar-side" aria-label="排名方向"><option>净流入</option><option>净流出</option></select><div id="net-bars"></div></div>
      <div><b>股票相关 ETF 池 · 滚动五日净申赎</b>
      <svg id="pool-line" viewBox="0 0 400 140" aria-label="最近60个窗口的五日净申赎"></svg>
      <input id="pool-day" type="range" min="0" max="${points.length-1}" value="${points.length-1}" aria-label="查看历史窗口"><output id="pool-value"></output>
      <small>含跨境，样本随日期变化。与上方境内池分开计算。</small></div></div>`);
    document.querySelector('.site-header').after(panel);
    if(quotes?.day===d.as_of){
      const q=quotes;
      panel.insertAdjacentHTML('beforeend',`<div class="quote-strip">
        <button id="open-index-coverage" type="button">指数四象限　<strong>${q.complete} / ${q.groups}</strong> 组可画 ↗</button>
        <span>补源后新增 ${q.added} 组 · 仍缺 ${q.groups-q.complete} 组</span>
        <span>行业行情完整 ${q.strict_prices} / ${q.windows} 个窗口</span>
        <a download href="reports/index-quote-coverage.csv">逐组来源及缺口 ↓</a>
      </div>`);
      $('open-index-coverage').onclick=()=>{
        date.value=String(data.snapshots.length-1);only.checked=true;changeView('index',true);
        $('scope-summary').scrollIntoView();
      };
    }
    const side=$('bar-side'),ring=$('net-ring');
    function bars(){
      const a=side.selectedIndex?down:up,sum=side.selectedIndex?-neg:pos;
      ring.firstElementChild.textContent=side.value+' '+(pos>neg?fmt(sum*100/(pos-neg),1)+'%':'—');
      $('net-bars').innerHTML=a.slice(0,5).map(r=>`<button style="--w:${100*r.flow_cny/a[0].flow_cny}%;--tone:${side.selectedIndex?'#f2dfd4':'#deebe3'}" data-bar="${safe(r.label)}">${safe(r.label)}　${money(r.flow_cny)}</button>`).join('')||'该方向暂无行业';
      $('net-bars').querySelectorAll('button').forEach(b=>b.onclick=()=>openSector(b.dataset.bar));
    }
    side.onchange=bars;ring.onclick=()=>{side.selectedIndex=1-side.selectedIndex;bars()};bars();
    const chart=$('pool-line'),slider=$('pool-day'),scale=Math.max(1,...points.map(p=>Math.abs(p.v)));
    const x=i=>6+388*i/Math.max(1,points.length-1),y=v=>70-62*v/scale;
    chart.innerHTML='<path d="M6 70H394" stroke="#ccd5cf"/><path fill="none" stroke="#28755b" stroke-width="2" d="'+points.map((p,i)=>p.v==null?'':(points[i-1]?.v==null?'M':'L')+x(i)+' '+y(p.v)).join(' ')+'"/><circle r="5" fill="#b46f49"/>';
    slider.oninput=()=>{const i=+slider.value,p=points[i],dot=chart.lastElementChild;dot.setAttribute('cx',x(i));dot.setAttribute('cy',y(p.v));dot.style.display=p.v==null?'none':'';
      $('pool-value').textContent=p.day+' · '+p.n+'只 · '+signed(p.v)+' 亿元'};
    chart.onpointermove=e=>{const px=new DOMPoint(e.clientX,e.clientY).matrixTransform(chart.getScreenCTM().inverse()).x;slider.value=Math.round((px-6)/388*(points.length-1));slider.oninput()};slider.oninput();
    panel.querySelectorAll('[data-jump]').forEach(b=>b.onclick=()=>openSector(b.dataset.jump));
    function openSector(label){
      date.value=String(data.snapshots.findIndex(s=>s.as_of===d.as_of));
      drillIndustry(label,'index');$('scope-summary').scrollIntoView();
    }
  }
  overview(window.LATEST_INDUSTRY);
  const viewState={view:'industry',sector:null,index:null};
  let drillCache=null;
  let membershipCache=null;
  function groupForEtf(code,i){
    if(membershipCache?.i!==i){const map=new Map();for(const g of data.snapshots[i].groups)for(const c of g.member_codes)map.set(c,map.has(c)?null:g);membershipCache={i,map}}
    return membershipCache.map.get(code);
  }
  function sectorScope(){
    if(!viewState.sector)return null;
    const i=Number(date.value),cacheKey=i+'|'+viewState.sector;
    if(drillCache?.key===cacheKey)return drillCache;
    const source=data.snapshots[i].as_of===window.LATEST_INDUSTRY.as_of?window.INDUSTRY_DRILLDOWN:window.PAST_EDGES,position=source?.sectors.indexOf(viewState.sector),snap=source?.snapshots.find(s=>s.as_of===data.snapshots[i].as_of);
    const ledger=new Map((window.ETF_MAPPING_LEDGER?.records||[]).map(r=>[r.etf_code,r]));
    const groups=new Map(data.snapshots[i].groups.map(g=>[g.index_provider+':'+g.index_code,g])),nodes=new Map(),funds=new Map();
    for(const [code,edges] of snap?.funds||[]){
      const edge=edges.find(e=>e[0]===position);if(!edge)continue;
      const row=ledger.get(code),latest=window.LATEST_INDUSTRY,proof=latest?.as_of===data.snapshots[i].as_of?latest.index_weight_details.find(w=>w.provider+':'+w.index_code===row?.index_identity?.matching_key):null;
      const g=proof?(groups.get(proof.provider+':'+proof.index_code)||{index_provider:proof.provider,index_code:proof.index_code,index_name:proof.index_name,member_codes:proof.etf_codes,complete:false,missing_reasons:['index_endpoint_missing']}):groupForEtf(code,i);
      const linked=row?.verification_status==='verified'&&!row.mapping_conflict&&row.relation_type!=='enhanced_benchmark'&&(proof||g?.member_codes.includes(code))&&!(g.missing_reasons||[]).includes('known_index_change');
      const key=linked?g.index_provider+':'+g.index_code:'__unmapped';
      if(!nodes.has(key))nodes.set(key,{key,label:linked?g.index_name:'无可用被动指数关系／历史关联待核',group:linked?g:null,flow:0,base:0,codes:[]});
      const node=nodes.get(key),fund={code,flow:Number(edge[1]),base:Number(edge[2]),key};
      node.flow+=fund.flow;node.base+=fund.base;node.codes.push(code);funds.set(code,fund);
    }
    drillCache={key:cacheKey,nodes,funds};return drillCache;
  }
  function scopedEtfCodes(){
    const scope=sectorScope();
    if(scope){if(viewState.index)return new Set(scope.nodes.get(viewState.index)?.codes||[]);return new Set(scope.funds.keys())}
    if(viewState.index){const g=data.snapshots[Number(date.value)].groups.find(g=>g.index_provider+':'+g.index_code===viewState.index);return new Set(g?.member_codes||[])}
    return null;
  }
  function changeView(view,independent=false){
    viewState.view=view;
    if(independent){viewState.sector=null;viewState.index=null;$('sector-filter').value='all';$('focus').value='all';kind.value='all';quadrant.value='all';search.value='';$('etf-kind').value='all';$('etf-search').value=''}
    render();
  }
  function drillIndustry(label,target='industry'){
    viewState.sector=label;viewState.index=null;$('disclosed-sector').value=label;
    $('focus').value='all';$('sector-filter').value='all';kind.value='all';quadrant.value='all';search.value='';$('etf-search').value='';$('etf-kind').value='all';
    changeView(target);
  }
  function drillIndex(key){viewState.index=key;$('etf-search').value='';$('etf-kind').value='all';changeView('etf')}
  function renderScopeSummary(){
    const i=Number(date.value),snap=data.snapshots[i],primary=industryAt(i),scope=sectorScope();
    let title=primary?.past?'历史五日行业估算 · 已披露持仓':'最新五日行业估算',count='',amount=null,base=null,amountLabel='已识别行业五日敞口',items=[];
    if(scope){
      const nodes=[...scope.nodes.values()],node=viewState.index?scope.nodes.get(viewState.index):null;
      const funds=[...scope.funds.values()].filter(f=>!viewState.index||f.key===viewState.index);
      title=viewState.sector+(node?' / '+node.label:'');count=`${nodes.filter(n=>n.key!=='__unmapped').length}个已关联指数 · ${scope.funds.size}只已穿透ETF${scope.nodes.has('__unmapped')?' · '+scope.nodes.get('__unmapped').codes.length+'只指数关系待核':''}`;
      amount=funds.length?funds.reduce((n,f)=>n+f.flow,0):null;base=funds.reduce((n,f)=>n+f.base,0);
      const row=primary?.sector_rows.find(r=>r.label===viewState.sector);
      items=[['当前路径ETF',funds.length+'只'],['行业价格五日涨跌',row?.index_return_pct==null?'—':signed(Number(row.index_return_pct))+'%']];
    }else if(viewState.view==='index'){
      const good=current.filter(g=>g.complete),codes=new Set(good.flatMap(g=>g.member_codes));
      title='跟踪指数资金观察';count=`当前筛选${good.length}个完整指数 / ${snap.groups.length}个计算池指数 · ${codes.size}只ETF（去重）`;
      amount=good.length?good.reduce((n,g)=>n+g.net_flow_cny,0):null;base=good.reduce((n,g)=>n+g.baseline_aum_cny,0);amountLabel='当前完整指数整体申赎';
      items=[['已覆盖ETF',codes.size+'只'],['缺输入指数组',snap.groups.filter(g=>!g.complete).length+'组']];
    }else if(viewState.view==='etf'){
      const rows=etfData.snapshots[i].rows;title='单只ETF资金观察';count=`当日可算${rows.length}只 / ${Object.keys(etfData.meta).length}只股票相关观察池ETF`;
      amount=rows.length?rows.reduce((n,r)=>n+r[1],0):null;base=rows.reduce((n,r)=>n+r[2],0);amountLabel='可算ETF整体申赎';
      items=[['可算ETF',rows.length+'只'],['待补输入',etfData.snapshots[i].missing.length+'只']];
    }else{
      count=`${primary?.sector_rows.filter(r=>r.flow_cny!=null).length||0}/31个行业有敞口 · 资金可算${primary?.included_etf_count||0}只，权重可用${primary?.weighted_etf_count||0}只ETF / ${primary?.candidate_etf_count||0}只境内候选`;
      amount=primary?.input_flow_cny==null?null:primary.sector_rows.reduce((n,r)=>n+Number(r.flow_cny||0),0);
      base=primary?.baseline_aum_cny==null?0:Number(primary.baseline_aum_cny)-Number(primary.unknown_baseline_aum_cny);
      items=[['样本规模覆盖',primary?.sample_baseline_aum_coverage_pct==null?'—':fmt(primary.sample_baseline_aum_coverage_pct)+'%'],['已识别参考池规模',primary?.identified_reference_baseline_aum_pct==null?'—':fmt(primary.identified_reference_baseline_aum_pct)+'%']];
    }
    $('scope-title').textContent=title;$('scope-counts').textContent=count;
    $('scope-window').textContent=`观察日 ${snap.as_of} · 基期 ${snap.baseline_date} · 5个交易日`;
    items.unshift([amountLabel,amount==null?'—':signed(amount/1e8,4)+'亿元'],['对应基期敞口净流入率',amount==null||base<=0?'—':signed(amount/base*100,3)+'%']);
    $('scope-metrics').innerHTML=items.map(([label,value])=>`<div><small>${safe(label)}</small><strong>${safe(value)}</strong></div>`).join('');
    $('scope-back').hidden=!viewState.sector;$('scope-back').onclick=()=>{viewState.index=null;changeView('industry')};
    $('scope-reset').onclick=()=>changeView(viewState.view,true);
    const picker=$('scope-sector');if(!picker.options.length){picker.add(new Option('切换行业…',''));for(const row of primary?.sector_rows||[])picker.add(new Option(row.label,row.label))}
    picker.value=viewState.sector||'';picker.onchange=()=>{if(picker.value)drillIndustry(picker.value,viewState.view)};
  }
  function renderNavigation(){
    const labels={industry:'行业资金变化',index:'跟踪指数',etf:'单只ETF'};
    for(const view of Object.keys(labels)){
      $('view-'+view).hidden=view!==viewState.view;
      const button=document.querySelector('[data-main-view="'+view+'"]');button.setAttribute('aria-selected',String(view===viewState.view));
    }
    document.querySelectorAll('[data-index-control]').forEach(n=>n.hidden=viewState.view!=='index');
    const g=data.snapshots[Number(date.value)].groups.find(g=>g.index_provider+':'+g.index_code===viewState.index);
    $('view-breadcrumb').innerHTML=`<button type="button" data-path="all">全部</button>${viewState.sector?` <span>›</span> <button type="button" data-path="sector">${safe(viewState.sector)}</button>`:''}${viewState.index?` <span>›</span> <button type="button" data-path="index">${safe(g?.index_name||'无可用指数关系')}</button>`:''} <span>· ${labels[viewState.view]} · ${data.snapshots[Number(date.value)].as_of}</span>`;
    $('view-breadcrumb').querySelector('[data-path="all"]').onclick=()=>changeView('industry',true);
    const parent=$('view-breadcrumb').querySelector('[data-path="sector"]');if(parent)parent.onclick=()=>{viewState.index=null;changeView('industry')};
    const index=$('view-breadcrumb').querySelector('[data-path="index"]');if(index)index.onclick=()=>{viewState.index=null;changeView('index')};
    $('radar-views').dataset.view=viewState.view;
    $('drill-selected-indices').disabled=false;$('drill-selected-etfs').disabled=false;
    const scope=sectorScope();$('drill-breakdown').hidden=!scope||viewState.view==='industry';
    renderScopeSummary();
    if(viewState.view==='index')$('view-index').insertBefore($('drill-breakdown'),$('list-section'));
    if(viewState.view==='etf')$('view-etf').insertBefore($('drill-breakdown'),$('etf-flow-section'));
    if(!scope)return;
    const total=[...scope.funds.values()].reduce((n,r)=>n+r.flow,0);
    $('drill-scope-note').textContent=`${viewState.sector}：${scope.funds.size}只已穿透ETF的行业敞口合计${scope.funds.size?signed(total/1e8,4)+'亿元':'—（无可用穿透记录，不可按零处理）'}。指数按已核实关系分组，历史有效期仍待完整审定；无可用关系单列。每只ETF在该行业只计一次，指数整体申赎与行业贡献不能相加。`;
    if(viewState.view==='index'){
      $('drill-breakdown-title').textContent=`${viewState.sector} → 指数组贡献分解 · ${scope.funds.size}只ETF`;
      $('drill-breakdown-rows').innerHTML=[...scope.nodes.values()].sort((a,b)=>b.flow-a.flow).map(n=>`<tr data-drill-group="${safe(n.key)}" data-sector-flow="${n.flow}" data-fund-count="${n.codes.length}"><td>${safe(n.label)}<small>${safe(n.key==='__unmapped'?'关系待核':n.key)}</small></td><td>${signed(n.flow/1e8,4)}</td><td>${n.base>0?signed(n.flow/n.base*100,3)+'%':'—'}</td><td>${n.codes.length}只已穿透ETF</td><td><button type="button" data-drill-index="${safe(n.key)}">查看ETF →</button></td></tr>`).join('')||'<tr><td colspan="5">该日缺少可穿透输入，不以名称匹配补齐。</td></tr>';
      $('drill-breakdown-rows').querySelectorAll('[data-drill-index]').forEach(b=>b.onclick=()=>drillIndex(b.dataset.drillIndex));
    }else{
      const codes=scopedEtfCodes();$('drill-breakdown-title').textContent=`${viewState.sector} → ${g?.index_name||'ETF'}贡献分解 · ${codes.size}只ETF`;
      $('drill-breakdown-rows').innerHTML=[...scope.funds.values()].filter(r=>codes.has(r.code)).sort((a,b)=>b.flow-a.flow).map(r=>`<tr data-drill-fund="${safe(r.code)}" data-sector-flow="${r.flow}"><td>${safe(etfData.meta[r.code]?.name||r.code)}<small>${safe(r.code)}</small></td><td>${signed(r.flow/1e8,4)}</td><td>${r.base>0?signed(r.flow/r.base*100,3)+'%':'—'}</td><td>该ETF对${safe(viewState.sector)}的贡献</td><td>下方ETF图表为基金整体申赎</td></tr>`).join('')||'<tr><td colspan="5">当前路径暂无可穿透ETF。</td></tr>';
    }
  }
  let mappingCache=null;
  function mappingNumbers(r){
    const i=Number(date.value),snap=data.snapshots[i];
    if(!mappingCache||mappingCache.i!==i)mappingCache={i,etfs:new Map(etfData.snapshots[i].rows.map(v=>[v[0],v])),missing:new Map(etfData.snapshots[i].missing),groups:new Map(snap.groups.map(g=>[g.index_provider+':'+g.index_code,g]))};
    const fund=mappingCache.etfs.get(r.etf_code),group=groupForEtf(r.etf_code,i);
    const linked=r.verification_status==='verified'&&!r.mapping_conflict&&r.relation_type!=='enhanced_benchmark'&&group?.member_codes.includes(r.etf_code);
    const members=linked?[...new Set(group.member_codes)].map(c=>mappingCache.etfs.get(c)):[];
    const complete=members.length>0&&members.every(Boolean),totals=complete?[1,2,3].map(p=>members.reduce((sum,v)=>sum+v[p],0)):null;
    return {fund,group:linked?group:null,totals,missing:mappingCache.missing.get(r.etf_code)||'该ETF尚未纳入逐只股票ETF资金计算池',day:snap.as_of};
  }
  function renderMappingDetail(){
    const r=window.ETF_MAPPING_LEDGER?.records.find(r=>r.etf_code===mappingSelected),el=$('mapping-detail');
    if(!r){el.innerHTML='点击ETF名称，在这里查看该ETF、对应指数组和行业样本的资金数据。';return}
    const n=mappingNumbers(r),money=v=>v==null?'—':signed(v/1e8,4)+'亿元',ratio=v=>v==null?'—':signed(v,3)+'%';
    const historic=n.group?historicIndexWeights(n.group,n.day):null;
    const sectors=Object.entries(historic?.sector_weights_pct||{}).sort((a,b)=>Number(b[1])-Number(a[1])).slice(0,3);
    const industry=industryAt(Number(date.value));
    const industryRows=sectors.map(([label,w])=>{const row=industry?.sector_rows.find(s=>s.label===label);return `<tr><td>${safe(label)}<small>指数历史权重 ${fmt(Number(w),2)}% · ${safe(historic.economic_date)}</small></td><td>${row?.flow_cny==null?'—':money(Number(row.flow_cny))}</td><td>${row?.flow_ratio_pct==null?'—':ratio(Number(row.flow_ratio_pct))}</td><td>${row?.etf_count??'—'}只ETF的行业样本总额</td></tr>`}).join('');
    el.innerHTML=`<h3>${safe(r.name)} · ${safe(r.etf_code)} <small>观察日 ${safe(n.day)}</small></h3><div class="table-wrap"><table><thead><tr><th>层级</th><th>五日净申赎</th><th>净流入率</th><th>期末规模／范围</th></tr></thead><tbody><tr><td>单只ETF</td><td>${money(n.fund?.[1])}</td><td>${ratio(n.fund?.[4])}</td><td>${money(n.fund?.[3])}</td></tr><tr><td>${safe(r.index_name||'指数待核实')}<small>${safe(r.index_identity?.matching_key||'')}</small></td><td>${money(n.totals?.[0])}</td><td>${n.totals?.[1]>0?ratio(n.totals[0]/n.totals[1]*100):'—'}</td><td>${n.totals?money(n.totals[2])+' · '+n.group.member_codes.length+'只ETF':n.group?'指数组成员输入待齐':'未取得可用于汇总的对应关系'}</td></tr>${industryRows}</tbody></table></div><p class="view-note">${n.fund?'单只ETF金额独立于指数映射计算。':'单只ETF暂缺：'+safe(n.missing)+'。'} ${r.relation_type==='enhanced_benchmark'?'增强基准不当作被动跟踪指数汇总。':''} 行业行是同日全部已覆盖样本的行业敞口，不是该ETF的行业贡献，也不把该ETF全部净流入划给最大行业。${!sectors.length?'历史行业穿透证据未齐，未以当前行业快照补入。':''} 指数组金额仅在全部对应成员的资金输入齐全时展示，行情缺口不影响单独汇总申赎。</p>`;
    const notices=(window.EVENT_MONITOR?.events||[]).filter(e=>e.etf_code===r.etf_code);
    const states={active:'正常运作',liquidating:'清算阶段',delisted:'已退市'};
    if(notices.length)el.insertAdjacentHTML('beforeend',`<p class="view-note">生命周期：${safe(states[r.lifecycle_status]||r.lifecycle_status)} · ${notices.length}条事件公告记录；未来生效与待核实记录不提前改数。<a href="reports/DAILY_INCREMENTAL_EVENT_AUDIT.md">查看生效日期与证据</a></p>`);
  }
  function bindTrendTooltip(svg,points,{left,right,top,bottom,x,y,value,describe}){
    let tip=$('trend-tooltip');if(!tip){tip=document.createElement('div');tip.id='trend-tooltip';tip.className='trend-tooltip';tip.setAttribute('role','tooltip');document.body.appendChild(tip)}tip.hidden=true;
    const ns='http://www.w3.org/2000/svg',overlay=document.createElementNS(ns,'g'),line=document.createElementNS(ns,'line'),dot=document.createElementNS(ns,'circle');
    overlay.dataset.trendHover='';overlay.setAttribute('pointer-events','none');overlay.style.display='none';
    line.setAttribute('y1',top);line.setAttribute('y2',bottom);line.setAttribute('stroke','#697d70');line.setAttribute('stroke-dasharray','3 4');
    dot.setAttribute('r','4');dot.setAttribute('fill','#28755b');overlay.append(line,dot);svg.append(overlay);
    let active=points.length-1;
    const hide=()=>{tip.hidden=true;overlay.style.display='none'};
    const show=(i,event)=>{
      active=Math.max(0,Math.min(points.length-1,i));const point=points[active],v=value(point),px=x(active);
      line.setAttribute('x1',px);line.setAttribute('x2',px);dot.style.display=v==null?'none':'';
      if(v!=null){dot.setAttribute('cx',px);dot.setAttribute('cy',y(v))}
      overlay.style.display='';tip.innerHTML=describe(point);tip.hidden=false;
      const rect=svg.getBoundingClientRect(),cx=event?.clientX??rect.left+rect.width/2,cy=event?.clientY??rect.top+30;
      tip.style.left=Math.max(8,Math.min(cx+14,window.innerWidth-tip.offsetWidth-8))+'px';
      tip.style.top=Math.max(8,Math.min(cy+14,window.innerHeight-tip.offsetHeight-8))+'px';
      svg.dataset.hoverDate=point.date||point.as_of;
    };
    svg.setAttribute('tabindex','0');svg.setAttribute('aria-describedby','trend-tooltip');
    svg.onmousemove=event=>{const p=svg.createSVGPoint();p.x=event.clientX;p.y=event.clientY;const matrix=svg.getScreenCTM();if(!matrix)return;const local=p.matrixTransform(matrix.inverse());if(local.x<left-.5||local.x>right+.5){hide();return}show(Math.round((local.x-left)/(right-left)*(points.length-1)),event)};
    svg.onmouseleave=hide;svg.onblur=hide;svg.onfocus=()=>show(active);
    svg.onkeydown=event=>{if(event.key==='Escape'){hide();return}if(['ArrowLeft','ArrowRight','Home','End'].includes(event.key)){event.preventDefault();show(event.key==='Home'?0:event.key==='End'?points.length-1:active+(event.key==='ArrowRight'?1:-1))}};
  }
  function historicIndexWeights(g,day){const rows=window.INDEX_INDUSTRY_HISTORY?.indices[g.index_provider+':'+g.index_code]||[];return rows.filter(r=>r.economic_date<=day).at(-1)}
  function bubbleCategory(g,day){
    const row=historicIndexWeights(g,day),top=row?Object.entries(row.sector_weights_pct).sort((a,b)=>Number(b[1])-Number(a[1]))[0]:null;
    if(!top&&g.index_class==='Thematic')return {label:'主题（行业穿透待补）',fill:'#8c7d9b',date:null};
    if(!top)return {label:'行业证据待补',fill:'#98a29c',date:null};
    const index=(viewsData.sector_taxonomy||[]).indexOf(top[0]);
    return {label:(g.index_class==='Thematic'?'主题 · ':'')+top[0]+'（最大历史敞口）',fill:`hsl(${(index*137.508)%360},27%,48%)`,date:row.economic_date};
  }
  function paginate(rows,key,refresh){
    const n=50,signature=rows.map(r=>r.etf_code||r.index_code||r[0]).join('|');
    if(pagerState[key]?.signature!==signature)pagerState[key]={page:0,signature};
    const state=pagerState[key],pages=Math.max(1,Math.ceil(rows.length/n));state.page=Math.min(state.page,pages-1);
    let nav=$('pager-'+key);if(!nav){const tbody=$(key==='mapping'?'mapping-rows':key==='etf'?'etf-rows':'rows');tbody.closest('.table-wrap').insertAdjacentHTML('afterend','<div class="pagination" id="pager-'+key+'"></div>');nav=$('pager-'+key)}
    nav.innerHTML='<button '+(state.page?'':'disabled')+'>上一页</button> <span>第 '+(state.page+1)+' / '+pages+' 页，共 '+rows.length+' 条</span> <button '+(state.page<pages-1?'':'disabled')+'>下一页</button>';
    const bs=nav.querySelectorAll('button');bs[0].onclick=()=>{state.page--;refresh()};bs[1].onclick=()=>{state.page++;refresh()};
    return rows.slice(state.page*n,(state.page+1)*n);
  }
  async function renderMappings(){
    if(!window.ETF_MAPPING_LEDGER){await loader.mapping();}
    if($('mapping-view').value==='money')await loader.prepare({view:'etf'},Number(date.value));
    const ledger=window.ETF_MAPPING_LEDGER;
    if(!ledger){$('mapping-count').textContent='映射台账尚未载入。';return}
    const q=$('mapping-search').value.trim().toLowerCase(),status=$('mapping-status').value;
    const labels={verified:'已核实',pending:'待核实',unmatched:'未匹配',not_applicable:'不适用'};
    const rows=ledger.records.filter(r=>(status==='all'||r.verification_status===status)&&(!q||`${r.etf_code} ${r.name} ${r.index_code||''} ${r.index_name||''} ${r.theme_name||''} ${Object.keys(r.sw_membership_join?.sector_weights_pct||{}).join(' ')} ${r.fund_type||''}`.toLowerCase().includes(q)));
    const finance=$('mapping-view').value==='money',sort=$('mapping-sort').value;
    if(sort!=='name')rows.sort((a,b)=>{const pos=sort==='ratio'?4:sort==='aum'?3:1,av=mappingNumbers(a).fund?.[pos],bv=mappingNumbers(b).fund?.[pos];return av==null?(bv==null?0:1):bv==null?-1:bv-av});
    $('mapping-head').innerHTML=(finance?['ETF / 代码','跟踪指数或基准','行业或主题 · 当前证据','五日净申赎 · 亿元','净流入率','期末规模 · 亿元']:['ETF / 代码','跟踪指数或增强基准 / 代码','行业或主题','指数关系','行业依据 / 日期','来源 / 说明']).map(v=>'<th>'+safe(v)+'</th>').join('');
    $('mapping-section').classList.toggle('money-view',finance);
    const counts=ledger.status_counts||{};
    $('mapping-count').textContent=`累计 ${ledger.count} 个ETF代码：已核实 ${counts.verified||0}、待核实 ${counts.pending||0}、未匹配 ${counts.unmatched||0}、不适用 ${counts.not_applicable||0}；当前筛选 ${rows.length} 条。资金观察日 ${data.snapshots[Number(date.value)].as_of}，缺失显示—。`;
    $('mapping-rows').innerHTML=paginate(rows,'mapping',renderMappings).map(r=>{
      const sw=r.sw_membership_join,top=sw?Object.entries(sw.sector_weights_pct||{}).sort((a,b)=>b[1]-a[1])[0]:null;
      const sector=top?`${top[0]} ${fmt(top[1],2)}%（最大敞口，非单一归属）`:null;
      const kind=r.relation_type==='enhanced_benchmark'?'增强ETF：基准已核实，实际行业待持仓核查':r.asset_bucket==='commodity'?'商品（不归申万行业）':sector?sector:r.theme_name?'主题：'+r.theme_name:sw?'成分行业尚未识别':r.fund_type?.includes('货币')?'货币（不归申万行业）':r.fund_type?.includes('固收')?'债券（不归申万行业）':r.asset_bucket==='crossborder_equity'?'跨境（不强制归申万）':'行业敞口待补证';
      const index=r.mapping_conflict?r.index_candidates.map(c=>`${c.name}（${c.provider}:${c.code}）`).join('；'):r.index_name||'尚无已确认跟踪标的';
      const url=/^https?:\/\//.test(r.mapping_source||'')?`<a href="${safe(r.mapping_source)}" target="_blank" rel="noopener noreferrer">查看来源</a>`:'暂无来源';
      const providerUrl=/^https?:\/\//.test(r.provider_source||'')?` · <a href="${safe(r.provider_source)}" target="_blank" rel="noopener noreferrer">指数官方证据</a>`:'';
      const pendingNote=r.verification_status==='pending'&&r.pending_review?`<small>待证原因：${safe(r.pending_review.reason_zh)}；最新份额 ${safe(r.pending_review.last_shares_date||'未取得')}。不由映射缺口推断停牌。</small>`:'';
      const n=finance?mappingNumbers(r):null,button=`<button type="button" data-mapping-open="${safe(r.etf_code)}">${safe(r.name)}</button>`;
      if(finance)return `<tr><td>${button}<small>${safe(r.etf_code)} · ${safe(labels[r.verification_status])}</small></td><td>${safe(index)}<small>${safe(r.index_identity?.matching_key||'待核实')}</small></td><td>${safe(kind)}${pendingNote}</td><td class="${color(n.fund?.[1])}">${n.fund?signed(n.fund[1]/1e8,4):'—'}${!n.fund?'<small>'+safe(n.missing)+'</small>':''}</td><td>${n.fund?signed(n.fund[4],3)+'%':'—'}</td><td>${n.fund?fmt(n.fund[3]/1e8,4):'—'}</td></tr>`;
      return `<tr><td>${button}<small>${safe(r.etf_code)} · ${safe(r.exchange)}${r.lifecycle_status==='delisted'?' · 已退市':''}</small></td><td>${r.relation_type==='enhanced_benchmark'?'基准：':''}${safe(index)}<small>${safe(r.index_identity?.matching_key||r.index_code||'指数代码未确认')}</small></td><td>${safe(kind)}</td><td><span class="pill ${r.verification_status==='verified'?'':'pending'}">${labels[r.verification_status]}${r.relation_type==='enhanced_benchmark'?' · 基准':''}</span>${r.mapping_conflict?'<small>多指数冲突</small>':''}</td><td>${sw?'官方成分权重穿透，无单归属门槛':'尚无成分行业联查'}<small>${safe(sw?.weight_dates?.join('、')||'—')}</small></td><td>${url}${providerUrl}<small>${safe(r.relation_note)}</small>${pendingNote}</td></tr>`;
    }).join('')||'<tr><td colspan="6">没有匹配的ETF，请调整搜索或状态。</td></tr>';
    $('mapping-rows').querySelectorAll('[data-mapping-open]').forEach(b=>b.onclick=()=>{mappingSelected=b.dataset.mappingOpen;renderMappingDetail()});
    renderMappingDetail();
  }
  $('mapping-search').oninput=renderMappings;$('mapping-status').onchange=renderMappings;
  $('mapping-view').onchange=renderMappings;$('mapping-sort').onchange=renderMappings;
  data.snapshots.forEach((s,i) => date.add(new Option(s.as_of,String(i))));
  date.value=String(Math.max(0,data.snapshots.findIndex(s=>s.as_of===window.LATEST_INDUSTRY?.as_of)));
  $('status-badge').textContent=`部分覆盖 · 数据截止 ${data.snapshots.at(-1).as_of}`;
  $('update-status').textContent=['success','partial'].includes(updateStatus?.result)
    ? `${updateStatus.collection_warnings?.length?'同日缓存重算':updateStatus.result==='partial'?'部分更新':'更新完成'}：${updateStatus.finished_at_beijing.slice(0,16).replace('T',' ')} 北京时间 · 数据 ${updateStatus.as_of}`
    : updateStatus?.result==='failed' ? `更新失败，保留 ${data.snapshots.at(-1).as_of} 已验证数据：${updateStatus.public_reason||'数据源暂不可用或未通过校验，详见更新报告'}` : '尚无自动更新验收记录';
  if(window.SUPPLEMENT_STATUS){const h=window.SUPPLEMENT_STATUS;
    if(h.recent_collection?.result?.startsWith('finished')&&h.recent_collection.end===data.snapshots.at(-1).as_of&&(!updateStatus?.as_of||h.recent_collection.end>updateStatus.as_of)){
      $('update-status').textContent=`增量补采已完成 · 数据 ${h.recent_collection.end}，仍有缺口；定时更新验收未通过`;
    }
    const latest=window.LATEST_INDUSTRY;
    $('history-supplement-status').textContent=latest?`最新五日行业估算 · 权重可用${latest.weighted_etf_count}只ETF · 权重日期 ${latest.weight_date_range.join('／')} · 历史行业按披露持仓估算`:`历史补采 ${h.processed_on} · 行情观察截至${h.market_observation_as_of}`;
  }
  const a=data.audit_summary;
  $('mapping-audit').innerHTML=`<strong>映射审核（${safe(data.snapshots.at(-1).as_of)}）</strong><br>当前中证股票 ETF ${fmt(a.official_csi_equity_etfs,0)} 只；国证已复核候选 ${fmt(a.cni_reviewed_current_candidates,0)} 只，其中 ${fmt(a.cni_candidates_included_in_chart,0)} 只纳入滚动计算、${fmt(a.cni_late_listing_deferred,0)} 只新上市暂缓。其他被动股票候选 ${fmt(a.passive_stock_other_mapping_pending,0)} 只尚未纳入历史指数计算池（不等于映射台账待核实）；主动股票 ETF ${fmt(a.active_stock_without_tracking_index,0)} 只单列。完整仅指已映射成员的数据齐备。`;
  function displayName(g){return `${g.index_name || g.index_code}`}
  async function select(g,scroll=true){await loader.indexHistory(g);selectLoaded(g,scroll)}
  function selectLoaded(g,scroll=true){selected=g.index_code;const status=g.complete?'当前映射成员输入完整':'未达到完整条件';
    const missing=(g.missing_details||[]).map(d=>`${safe(d.etf_code)}${d.share_dates.length?'：缺份额 '+safe(d.share_dates.join('、')):''}${d.nav_dates.length?'：缺净值 '+safe(d.nav_dates.join('、')):''}${d.split_dates.length?'：折算待核 '+safe(d.split_dates.join('、')):''}`).join('<br>');
    $('detail').innerHTML=`<h3>${safe(displayName(g))} <small>${safe(g.index_code)}</small></h3><p>${safe(cls[g.index_class]||g.index_class||'未分类')} · ${safe(g.index_provider||'')} · ${status} · ETF ${g.computed_members}/${g.member_count} 只</p><div class="detail-grid"><div><small>指数五日涨跌</small><b class="${color(g.index_return_pct)}">${signed(g.index_return_pct,4)}%</b></div><div><small>五日净流入</small><b class="${color(g.net_flow_cny)}">${signed(g.net_flow_cny==null?null:g.net_flow_cny/1e8,4)} 亿元</b></div><div><small>流入率</small><b class="${color(g.flow_ratio_pct)}">${signed(g.flow_ratio_pct,4)}%</b></div><div><small>基期规模</small><b>${fmt(g.baseline_aum_cny==null?null:g.baseline_aum_cny/1e8,4)} 亿元</b></div><div><small>期末规模</small><b>${fmt(g.end_aum_cny==null?null:g.end_aum_cny/1e8,4)} 亿元</b></div></div><p class="detail-note">${g.missing_reasons.length?'待齐原因：'+g.missing_reasons.map(r=>safe(reasons[r]||r)).join('、')+'。':'数值由窗口内完整输入计算；历史映射有效期仍在审计。'}${missing?'<br>'+missing:''}<br>当前存续计算成员：${safe((g.member_codes||[]).join('、'))}${g.excluded_delisted_member_codes?.length?'；退市排除：'+safe(g.excluded_delisted_member_codes.join('、'))+'（采用存续成员可比窗口）':''}</p>`;
    const chosen=data.snapshots[Number(date.value)];
    const extra=quotes?.day===chosen.as_of&&g.index_provider==='CSI'?quotes.used[g.index_code]:null;
    if(extra)$('detail').insertAdjacentHTML('beforeend','<p class="detail-note">补充行情 · '+Object.entries(extra).map(([d,v])=>safe(d+' '+v)).join(' / ')+'</p>');
    const history=loader.history(g).filter(s=>s.date<=data.snapshots[Number(date.value)].as_of);
    const valid=history.filter(r=>r.group?.complete);const extent=Math.max(1,...valid.map(r=>Math.abs(r.group.net_flow_cny/1e8)));
    const px=i=>70+i/Math.max(1,history.length-1)*860,py=v=>125-v/extent*85;let path='',connected=false;
    history.forEach((r,i)=>{if(!r.group?.complete){connected=false;return}path+=(connected?' L':' M')+px(i)+' '+py(r.group.net_flow_cny/1e8);connected=true});
    $('detail').insertAdjacentHTML('beforeend',`<h3>指数组历史 · 滚动五日净申赎</h3><p class="detail-note">${safe(history[0]?.date)} 至 ${safe(history.at(-1)?.date)}，${valid.length}/${history.length}个窗口输入完整；缺口断线，不补零。此图是按跟踪指数归并的五日金额序列，不是申万行业历史汇总，也不累计重叠窗口。</p><svg id="index-flow-history" viewBox="0 0 1000 250" role="img" aria-label="指数组历史五日净申赎曲线"><line x1="70" x2="930" y1="125" y2="125" stroke="#bdc9bd"/><path d="${path}" fill="none" stroke="#28755b" stroke-width="2"/><text x="70" y="25">五日净申赎 · 亿元</text><text x="70" y="235">${safe(history[0]?.date)}</text><text x="820" y="235">${safe(history.at(-1)?.date)}</text><text x="15" y="44">${fmt(extent,0)}</text><text x="15" y="214">-${fmt(extent,0)}</text></svg>`);
    bindTrendTooltip($('index-flow-history'),history,{left:70,right:930,top:35,bottom:215,x:px,y:py,value:p=>p.group?.complete?p.group.net_flow_cny/1e8:null,
      describe:p=>`<strong>${safe(p.date)} · ${safe(displayName(g))}</strong><p>${p.group?.complete?'五日净申赎 '+signed(p.group.net_flow_cny/1e8,4)+'亿元<br>净流入率 '+signed(p.group.flow_ratio_pct,3)+'%<br>期末规模 '+fmt(p.group.end_aum_cny/1e8,4)+'亿元':'该窗口输入不完整，缺失未按零处理'}</p><small>成员 ${p.group?.computed_members??0}/${p.group?.member_count??0} · ${safe((p.group?.missing_reasons||[]).map(r=>reasons[r]||r).join('、'))}</small>`});
    $('detail').insertAdjacentHTML('beforeend','<button type="button" id="index-to-etfs">查看旗下ETF →</button>');
    $('index-to-etfs').onclick=()=>drillIndex(g.index_provider+':'+g.index_code);
    document.querySelectorAll('[data-code]').forEach(el=>el.classList.toggle('selected',el.dataset.code===selected));
    if(scroll)$('detail-section').scrollIntoView({behavior:'smooth',block:'nearest'});
  }
  (viewsData.sector_taxonomy||[]).forEach(label=>$('sector-filter').add(new Option(label,label)));
  function filtered(s){const q=search.value.trim().toLowerCase(),focus=$('focus').value,sector=$('sector-filter').value;
    return s.groups.filter(g=>{
      const historical=historicIndexWeights(g,s.as_of),hasWeights=!!historical;
      const scope=focus==='all'||(focus==='sw-industry'?hasWeights:focus==='industry'?g.index_class==='Sector':focus==='theme'?g.index_class==='Thematic':focus==='crossborder'?g.member_codes.some(code=>viewsData.crossborder_meta[code]&&viewsData.crossborder_meta[code].asset_class==='股票'):['Sector','Thematic','CNI'].includes(g.index_class));
      const linkedScope=sectorScope();if(viewState.sector&&!linkedScope.nodes.has(g.index_provider+':'+g.index_code))return false;
      return scope&&(sector==='all'||hasWeights&&Number(historical.sector_weights_pct[sector]||0)>0)&&(kind.value==='all'||g.index_class===kind.value)&&(!only.checked||g.complete)&&(quadrant.value==='all'||quadrantOf(g)===quadrant.value)&&(!q||`${g.index_code} ${g.index_name} ${(g.member_codes||[]).join(' ')}`.toLowerCase().includes(q))})}
  function sortValue(g){return sortKey==='name'?displayName(g):sortKey==='class'?g.index_class:sortKey==='return'?g.index_return_pct:sortKey==='flow'?g.net_flow_cny:sortKey==='ratio'?g.flow_ratio_pct:sortKey==='aum'?g.end_aum_cny:g.member_count}
  function list(groups){const sorted=[...groups].sort((a,b)=>{const av=sortValue(a),bv=sortValue(b);if(av==null)return bv==null?0:1;if(bv==null)return -1;const cmp=typeof av==='string'?String(av).localeCompare(String(bv),'zh-CN'):av-bv;return (descending?-cmp:cmp)||a.index_code.localeCompare(b.index_code)});
    $('rows').innerHTML=paginate(sorted,'index',()=>list(current)).map(g=>`<tr data-code="${safe(g.index_code)}" class="${selected===g.index_code?'selected':''}"><td><button type="button" data-open="${safe(g.index_code)}">${safe(displayName(g))}<small>${safe(g.index_code)}</small></button></td><td>${safe(cls[g.index_class]||g.index_class||'—')}</td><td class="${color(g.index_return_pct)}">${signed(g.index_return_pct)}%</td><td class="${color(g.net_flow_cny)}">${signed(g.net_flow_cny==null?null:g.net_flow_cny/1e8)}</td><td class="${color(g.flow_ratio_pct)}">${signed(g.flow_ratio_pct)}%</td><td>${fmt(g.end_aum_cny==null?null:g.end_aum_cny/1e8)}</td><td>${g.computed_members}/${g.member_count}</td><td><span class="pill ${g.complete?'':'pending'}">${g.complete?'输入完整':'待齐'}</span></td></tr>`).join('')||'<tr><td colspan="8">没有匹配的指数，请调整筛选。</td></tr>';
    $('list-count').textContent=`${groups.length} 个指数；点击任意行查看精确数值。`;
    $('rows').querySelectorAll('tr[data-code]').forEach(row=>{row.style.cursor='pointer';row.onclick=()=>select(groups.find(g=>g.index_code===row.dataset.code))});
    document.querySelectorAll('th button[data-sort]').forEach(el=>{el.classList.toggle('active',el.dataset.sort===sortKey);el.setAttribute('aria-sort',el.dataset.sort===sortKey?(descending?'descending':'ascending'):'none')});
  }
  function chart(groups){const good=groups.filter(g=>g.complete&&g.index_return_pct!=null&&g.flow_ratio_pct!=null);
    const xlim=Math.max(1,Math.ceil(Math.max(...good.map(g=>Math.abs(g.index_return_pct)),0)));
    const ylim=Math.max(5,Math.ceil(Math.max(...good.map(g=>Math.abs(g.flow_ratio_pct)),0)/5)*5);
    const x=v=>500+v/xlim*430,y=v=>325-v/ylim*270;
    let h='<rect x="70" y="55" width="860" height="540" fill="#fbfdfb"/>';
    for(const v of [-xlim,-xlim/2,0,xlim/2,xlim])h+=`<line x1="${x(v)}" x2="${x(v)}" y1="55" y2="595" stroke="${v===0?'#84968a':'#e2e9e2'}"/><text x="${x(v)}" y="615" text-anchor="middle">${fmt(v,1)}%</text>`;
    for(const v of [-ylim,-ylim/2,0,ylim/2,ylim])h+=`<line x1="70" x2="930" y1="${y(v)}" y2="${y(v)}" stroke="${v===0?'#84968a':'#e2e9e2'}"/><text x="52" y="${y(v)+4}" text-anchor="end">${fmt(v,1)}%</text>`;
    h+='<text class="quadrant-name" x="90" y="90">逆势加仓</text><text class="quadrant-name" x="790" y="90">趋势确认</text><text class="quadrant-name" x="90" y="570">趋势瓦解</text><text class="quadrant-name" x="790" y="570">获利了结</text><text x="75" y="33">五日净流入率 ↑</text><text x="767" y="640">指数五日涨跌 →</text>';
    const maxAum=Math.max(1,...good.map(g=>g.end_aum_cny));
    good.sort((a,b)=>b.end_aum_cny-a.end_aum_cny).forEach(g=>{const category=bubbleCategory(g,data.snapshots[Number(date.value)].as_of);const r=Math.sqrt(g.end_aum_cny/maxAum)*29;h+=`<circle class="bubble ${selected===g.index_code?'selected':''}" data-code="${safe(g.index_code)}" tabindex="0" role="button" aria-label="${safe(displayName(g))}，五日涨跌 ${signed(g.index_return_pct)}%，净流入率 ${signed(g.flow_ratio_pct)}%" cx="${x(g.index_return_pct)}" cy="${y(g.flow_ratio_pct)}" r="${r}" fill="${category.fill}" fill-opacity=".62"><title>${safe(displayName(g))} ${safe(g.index_code)} · ${signed(g.index_return_pct)}% / ${signed(g.flow_ratio_pct)}% · ${safe(category.label)} · 权重经济日${safe(category.date||'未使用')}</title></circle>`});
    if(!good.length)h+='<text x="500" y="320" text-anchor="middle">当前筛选没有可绘制的完整指数</text>';
    $('chart').innerHTML=h;$('chart').querySelectorAll('circle').forEach(el=>{const open=()=>select(good.find(g=>g.index_code===el.dataset.code));el.onclick=open;el.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();open()}}});
  }
  function etfChart(rows,meta,snap){
    const plotted=rows.filter(r=>Number.isFinite(r[5])&&Number.isFinite(r[4])&&r[3]>0);
    const withheld=rows.length-plotted.length;
    const xlim=Math.max(1,Math.ceil(Math.max(0,...plotted.map(r=>Math.abs(r[5])))));
    const ylim=Math.max(5,Math.ceil(Math.max(0,...plotted.map(r=>Math.abs(r[4])))/5)*5);
    const x=v=>500+v/xlim*430,y=v=>325-v/ylim*270;
    let h='<rect x="70" y="55" width="860" height="540" fill="#fbfdfb"/>';
    for(const v of [-xlim,-xlim/2,0,xlim/2,xlim])h+=`<line x1="${x(v)}" x2="${x(v)}" y1="55" y2="595" stroke="${v===0?'#84968a':'#e2e9e2'}"/><text x="${x(v)}" y="615" text-anchor="middle">${fmt(v,1)}%</text>`;
    for(const v of [-ylim,-ylim/2,0,ylim/2,ylim])h+=`<line x1="70" x2="930" y1="${y(v)}" y2="${y(v)}" stroke="${v===0?'#84968a':'#e2e9e2'}"/><text x="52" y="${y(v)+4}" text-anchor="end">${fmt(v,1)}%</text>`;
    h+='<text class="quadrant-name" x="90" y="90">逆势加仓</text><text class="quadrant-name" x="790" y="90">趋势确认</text><text class="quadrant-name" x="90" y="570">趋势瓦解</text><text class="quadrant-name" x="790" y="570">获利了结</text><text x="75" y="33">ETF 五日净流入率 ↑</text><text x="738" y="640">ETF 五日净值涨跌 →</text>';
    const maxAum=Math.max(1,...plotted.map(r=>r[3]));
    plotted.sort((a,b)=>b[3]-a[3]).forEach(r=>{const code=r[0],m=meta[code],radius=Math.max(2.5,Math.sqrt(r[3]/maxAum)*22);h+=`<circle class="bubble ${etfSelected===code?'selected':''}" data-etf-code="${safe(code)}" tabindex="0" role="button" aria-label="${safe(m.name)} ${safe(code)}，净值涨跌 ${signed(r[5])}%，净流入率 ${signed(r[4])}%" cx="${x(r[5])}" cy="${y(r[4])}" r="${radius}" fill="${r[4]>=0?'#28755b':'#b96953'}" fill-opacity=".38"><title>${safe(m.name)} ${safe(code)} · 净值 ${signed(r[5])}% · 流入率 ${signed(r[4])}%</title></circle>`});
    if(!plotted.length)h+='<text x="500" y="320" text-anchor="middle">当前筛选没有可绘制的 ETF</text>';
    $('etf-chart').innerHTML=h;
    $('etf-chart-count').textContent=`${plotted.length} 只 ETF 可绘制；${withheld} 只因现金分红等回报口径待核，仅显示资金流。横轴为拆分调整后的单位净值涨跌，未把分红当作申赎。气泡面积代表期末规模。`;
    const byCode=new Map(rows.map(r=>[r[0],r]));
    function open(code){const r=byCode.get(code);if(!r)return;etfSelected=code;const m=meta[code];
      $('etf-detail').innerHTML=`<h3>${safe(m.name)} <small>${safe(code)}</small></h3><p>${safe(m.kind)}${m.index_code?' · 跟踪指数 '+safe(m.index_name||m.index_code)+'（'+safe(m.index_code)+'）':''} · 截至 ${safe(snap.as_of)}</p><div class="detail-grid"><div><small>ETF 五日净值涨跌</small><b class="${color(r[5])}">${signed(r[5],4)}%</b></div><div><small>五日净流入</small><b class="${color(r[1])}">${signed(r[1]/1e8,4)} 亿元</b></div><div><small>五日净流入率</small><b class="${color(r[4])}">${signed(r[4],4)}%</b></div><div><small>基期规模</small><b>${fmt(r[2]/1e8,4)} 亿元</b></div><div><small>期末规模</small><b>${fmt(r[3]/1e8,4)} 亿元</b></div></div><p class="detail-note">五日净流入＝逐日（当日份额－前日份额×已核实拆分倍数）×当日单位净值之和；流入率＝净流入÷基期规模。${r[5]==null?'窗口内有分红事件，净值涨跌待核，未绘制气泡。':'净值涨跌已调整已核实拆分；未发生已记录的现金分红事件。'}</p>`;
      $('etf-chart').querySelectorAll('[data-etf-code]').forEach(el=>el.classList.toggle('selected',el.dataset.etfCode===code));
      $('etf-rows').querySelectorAll('[data-etf-code]').forEach(el=>el.classList.toggle('selected',el.dataset.etfCode===code));
    }
    $('etf-chart').querySelectorAll('[data-etf-code]').forEach(el=>{el.onclick=()=>open(el.dataset.etfCode);el.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();open(el.dataset.etfCode)}}});
    $('etf-rows').querySelectorAll('[data-etf-code]').forEach(el=>{el.onclick=()=>open(el.dataset.etfCode);el.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();open(el.dataset.etfCode)}}});
    if(etfSelected&&byCode.has(etfSelected))open(etfSelected);
    else $('etf-detail').textContent='点击 ETF 气泡或列表，查看这只基金的计算结果。';
  }
  function renderEtfs(){
    const snap=etfData.snapshots[Number(date.value)];
    const q=$('etf-search').value.trim().toLowerCase(),kind=$('etf-kind').value;
    const meta=etfData.meta;
    const allowed=scopedEtfCodes();
    const rows=snap.rows.filter(r=>{const m=meta[r[0]];return (!allowed||allowed.has(r[0]))&& (kind==='all'||m.kind===kind)&&(!q||`${r[0]} ${m.name} ${m.index_code||''} ${m.index_name||''}`.toLowerCase().includes(q))});
    rows.sort((a,b)=>Math.abs(b[1])-Math.abs(a[1]));
    $('etf-count').textContent=(viewState.sector&&!sectorScope().funds.size?'该行业本日没有可用穿透记录，无法确认下钻成员；不可按零处理。 ':'')+`本窗口 ${snap.rows.length} 只股票相关 ETF 可逐只计算；当前筛选 ${rows.length} 只。路径内另 ${snap.missing.filter(r=>!allowed||allowed.has(r[0])).length} 只缺连续输入或基期，未填零。下方金额为ETF整体申赎；行业贡献见上方分解。`;
    const scale=Math.max(1,...rows.map(r=>Math.abs(r[1])));
    function bars(target,positive){
      const top=rows.filter(r=>positive?r[1]>0:r[1]<0).sort((a,b)=>positive?b[1]-a[1]:a[1]-b[1]).slice(0,10);
      $(target).innerHTML=top.map(r=>{const m=meta[r[0]],amount=r[1]/1e8,width=Math.abs(r[1])/scale*100;return `<div class="etf-bar-row"><div class="etf-bar-label"><b>${safe(r[0])}</b><span title="${safe(m.name)}">${safe(m.name)}</span><strong class="${positive?'positive':'negative'}">${signed(amount,2)} 亿</strong></div><div class="etf-bar-track"><span class="${positive?'in':'out'}" style="width:${width}%"></span></div></div>`}).join('')||'<p>当前筛选没有对应 ETF。</p>';
    }
    bars('etf-in-bars',true);bars('etf-out-bars',false);
    $('etf-rows').innerHTML=paginate(rows,'etf',renderEtfs).map(r=>{const m=meta[r[0]];return `<tr data-etf-code="${safe(r[0])}" tabindex="0"><td><b>${safe(m.name)}</b><small>${safe(r[0])}</small></td><td>${safe(m.index_name||m.kind)}<small>${safe(m.index_code||m.kind)}</small></td><td class="${color(r[1])}">${signed(r[1]/1e8,3)}</td><td class="${color(r[5])}">${signed(r[5],2)}%</td><td class="${color(r[4])}">${signed(r[4],2)}%</td><td>${fmt(r[2]/1e8,3)}</td><td>${fmt(r[3]/1e8,3)}</td></tr>`}).join('')||'<tr><td colspan="7">没有匹配的 ETF。</td></tr>';
    etfChart(rows,meta,snap);
  }
  const crossLabels=[...new Set(Object.values(viewsData.crossborder_meta).map(m=>m.label))].sort((a,b)=>a.localeCompare(b,'zh-CN'));
  crossLabels.forEach(label=>$('crossborder-filter').add(new Option(label,label)));
  function renderViews(){
    if($('crossborder-filter').options.length<2){const labels=[...new Set(Object.values(viewsData.crossborder_meta).map(m=>m.label))];labels.forEach(l=>$('crossborder-filter').add(new Option(l,l)))}
    const snap=viewsData.snapshots[Number(date.value)];
    const filter=$('crossborder-filter').value,meta=viewsData.crossborder_meta;
    const activeCodes=new Set(snap.crossborder_active_codes||[]);
    const selected=Object.values(meta).filter(m=>activeCodes.has(m.code)&&(filter==='all'||m.label===filter));
    const selectedCodes=new Set(selected.map(m=>m.code));
    const rows=snap.crossborder_rows.filter(r=>selectedCodes.has(r.code));
    const missing=snap.crossborder_missing.filter(r=>selectedCodes.has(r.code));
    const byLabel=new Map();
    for(const m of selected){if(!byLabel.has(m.label))byLabel.set(m.label,{label:m.label,asset:m.asset_class,total:0,complete:0,flow:0,aum:0});byLabel.get(m.label).total++}
    for(const r of rows){const g=byLabel.get(r.label);g.complete++;g.flow+=r.flow_cny;g.aum+=r.end_aum_cny}
    $('crossborder-count').textContent=`当前归类 ${selected.length} 只；本窗口可计算 ${rows.length} 只，另 ${missing.length} 只有份额或净值缺口。`;
    const lastAvailable=label=>{for(let i=Number(date.value);i>=0;i--){if(viewsData.snapshots[i].crossborder_rows.some(r=>r.label===label))return viewsData.snapshots[i].as_of}return null};
    $('crossborder-summary').innerHTML=[...byLabel.values()].sort((a,b)=>b.aum-a.aum).map(g=>`<tr><td>${safe(g.label)}</td><td>${safe(g.asset)}</td><td>${g.complete} / ${g.total}</td><td>${safe(lastAvailable(g.label)||'—')}</td><td class="${g.complete?color(g.flow):''}">${g.complete?signed(g.flow/1e8,3):'—'}</td><td>${g.complete?fmt(g.aum/1e8,3):'—'}</td></tr>`).join('')||'<tr><td colspan="6">无匹配方向。</td></tr>';
    const pendingCodes=new Set(window.NAV_PENDING?.as_of===snap.as_of?window.NAV_PENDING.records.filter(r=>r.status==='nav_pending_t1').map(r=>r.code):[]);
    const combined=[...rows.map(r=>({code:r.code,label:r.label,flow:r.flow_cny,ratio:r.flow_ratio_pct,latestNav:snap.as_of,status:'事后同日净值可算；原始披露时间待核'})),
                    ...missing.map(r=>({code:r.code,label:meta[r.code].label,flow:null,latestNav:r.latest_nav_date,status:r.missing_nav.length?(pendingCodes.has(r.code)?'净值待披露 T+1（规则判定）':'缺单位净值'):r.missing_shares.length?'缺份额':'折算待核'}))]
      .sort((a,b)=>Math.abs(b.flow||0)-Math.abs(a.flow||0));
    $('crossborder-rows').innerHTML=combined.map(r=>`<tr><td>${safe(meta[r.code].name)}<small>${safe(r.code)}</small></td><td>${safe(meta[r.code].tracking_name||'待核')}</td><td>${safe(r.label)}</td><td>—<small>币种与海外日历待核</small></td><td>—<small>缺同区间汇率</small></td><td>${r.ratio==null?'—':signed(r.ratio,3)+'%'}</td><td>—<small>缺对齐收盘价</small></td><td class="${color(r.flow)}">${signed(r.flow==null?null:r.flow/1e8,3)}</td><td>${safe(r.latestNav||'—')}</td><td>未知<small>不由份额不变推断</small></td><td>${safe(r.status)}</td></tr>`).join('')||'<tr><td colspan="11">当前窗口无可列 ETF。</td></tr>';
  }
  function renderAttribution(){
    const report=attributionData.snapshots[Number(date.value)];
    const facts=window.AGENT_ATTRIBUTION,published=window.PUBLISHED_ATTRIBUTION;
    if(facts?.as_of===data.snapshots[Number(date.value)].as_of){
      const t=facts.totals;
      let html=`<p>境内五日可比样本 · 当日净申赎 ${signed(Number(t.day_input_cny)/1e8,4)} 亿元，五日 ${signed(Number(t.five_day_input_cny)/1e8,4)} 亿元。五日未分配 ${signed(Number(t.five_day_unknown_cny)/1e8,4)} 亿元。</p>`;
      html+=facts.narrative.map(s=>`<p>${safe(s)}</p>`).join('');
      if(published?.as_of===facts.as_of&&published.version===facts.version){
        html+='<h3>人工审核的原因假设</h3>';
        const news=new Map(published.news.map(r=>[r.id,r]));
        html+=published.hypotheses.map(h=>`<p><b>${safe(h.fact_id.split(':')[1])}</b> · ${safe(h.reason)}<br>${h.news_ids.map(id=>{const n=news.get(id);return n?`<a href="${safe(n.url)}" target="_blank" rel="noopener">${safe(n.title)}</a>`:''}).join(' / ')}</p>`).join('')||'<p>本次仅发布数字事实。</p>';
      }else html+='<p>当前尚无与此数据版本对应的审核版原因分析。</p>';
      html+='<p><a href="reports/DAILY_ATTRIBUTION.md">归因草稿及引用</a> · <a href="docs/ONLINE_VERSION.md" target="_blank" rel="noopener">进入工作台复核资料与归因 ↗</a></p>';
      $('attribution-facts').innerHTML=html;
      $('attribution-caution').textContent='当日金额使用五日输入完整的可比样本。行业贡献为申赎按权重拆分，新闻背景与可能原因均需核实，无法据此识别同一笔资金的跨行业转移。';return;
    }
    $('attribution-facts').innerHTML=report.facts.map(f=>`<p>${safe(f)}</p>`).join('')||'<p>本日没有足够数据生成数字摘要。</p>';
    $('attribution-caution').textContent=report.caution+' 当前为规则生成的数字摘要，尚未接入模型和新闻证据。';
  }
  function renderSwExposure(){
    const exposure=window.SW_EXPOSURE;
    if(!exposure){$('sw-exposure-count').textContent='行业成分联查尚未生成。';return}
    const snapshot=data.snapshots[Number(date.value)],latest=data.snapshots.at(-1).as_of;
    const current=snapshot.as_of===latest;
    const groups=new Map(snapshot.groups.map(g=>[g.index_code,g]));
    $('sw-exposure-count').textContent=`官方31行业底表覆盖 ${exposure.stock_count} 只股票；${exposure.records.length} 个指数取得权重联查，另 ${exposure.errors.length} 个指数待补。观测时间 ${exposure.observed_at.slice(0,10)}。${current?'':'当前选择是历史日期，资金金额暂不与当前持仓快照拼接。'}`;
    $('sw-exposure-rows').innerHTML=exposure.records.map(r=>{
      const top=Object.entries(r.sector_weights_pct).sort((a,b)=>b[1]-a[1])[0],g=groups.get(r.index_code);
      const valid=current&&r.weight_dates.every(d=>d<=snapshot.as_of);
      return `<tr><td>${safe(r.index_name)}<small>${safe(r.provider+':'+r.index_code)}</small></td><td>${safe(top?.[0]||'成分行业未知')}<small>仅列最大敞口，不作单行业归属</small></td><td>${top?fmt(top[1],2)+'%':'—'}</td><td>${fmt(r.unknown_weight_pct,2)}%</td><td>${safe(r.weight_dates.join('、'))}</td><td>${valid&&g?.complete?signed(g.net_flow_cny/1e8,3):'—'}</td></tr>`;
    }).join('')||'<tr><td colspan="6">尚无可用成分股联查记录。</td></tr>';
  }
  function renderWeightedIndustry(){
    const snapshot=data.snapshots[Number(date.value)],live=window.WEIGHTED_INDUSTRY;
    const value=live?.as_of===snapshot.as_of?live:window.HISTORICAL_REPORT_INDUSTRY?.snapshots.find(s=>s.as_of===snapshot.as_of);
    if(!value||value.as_of!==snapshot.as_of){
      $('sector-count').textContent='该观察日尚无可用的历史行业权重，保留日期边界，不用当前权重倒填。';
      $('sector-rows').innerHTML=(viewsData.sector_taxonomy||[]).map(s=>`<tr><td>${safe(s)}</td><td colspan="6">历史时点权重尚未归档</td></tr>`).join('');
      $('industry-unknown-rows').innerHTML='<tr><td colspan="4">该日期暂不计算行业敞口。</td></tr>';return;
    }
    const observed=value.sector_rows.filter(r=>r.flow_cny!==null).length;
    $('sector-count').textContent=value.is_report_period_snapshot?`报告期末持仓回溯：${value.input_total.etf_count}只ETF，${observed}/31个行业有已披露权重贡献。其余仅表示本批披露未观察到贡献，不代表行业零流入。报告发布晚于经济日，非当时可知PIT。`:`${observed}/31个行业在已覆盖样本中有权重贡献；${value.input_total.etf_count}只可计算境内股票ETF（含宽基），${value.index_details.filter(r=>r.status==='weighted').length}个指数组使用官方权重。覆盖不等于全市场完整，行业ETF数量不可跨行相加。`;
    const amount=n=>n===null?'—':signed(Number(n)/1e8,3);
    $('sector-rows').innerHTML=[...value.sector_rows].sort((a,b)=>Math.abs(Number(b.flow_cny||0))-Math.abs(Number(a.flow_cny||0))).map(r=>`<tr><td>${safe(r.label)}</td><td class="${r.flow_cny===null?'':color(Number(r.flow_cny))}">${amount(r.flow_cny)}</td><td>${r.baseline_aum_cny===null?'—':fmt(Number(r.baseline_aum_cny)/1e8,3)}</td><td>${r.flow_ratio_pct===null?'—':signed(Number(r.flow_ratio_pct),3)+'%'}</td><td>${r.etf_count}</td><td>${r.index_count??'—'}</td><td>${r.flow_cny===null?'样本内暂无已识别权重贡献':value.is_report_period_snapshot?'报告期末持仓代理估算':'指数权重代理估算'}</td></tr>`).join('');
    $('industry-unknown-rows').innerHTML=[value.unknown_classification,value.missing_weight_files,value.weight_rounding].map(r=>`<tr><td>${safe(r.label)}</td><td>${amount(r.flow_cny)}</td><td>${r.etf_count??'—'}</td><td>${r.index_count??'—'}</td></tr>`).join('')+`<tr><td>可计算样本总额（行业＋未知＋尾差）</td><td>${amount(value.input_total.flow_cny)}</td><td>${value.input_total.etf_count}</td><td>${value.input_total.index_count??'—'}</td></tr>`;
    const publications=(value.fund_report_details||[]).map(r=>r.published_date).sort();
    $('industry-reconciliation').textContent=`基期 ${value.baseline_date}；金额守恒差 ${fmt(Number(value.conservation_error_cny),8)}元。另有${value.missing_etf_inputs.length}条ETF成员输入未齐，未估金额、未填零。流入率＝行业净申赎敞口÷同样本基期规模敞口；不需要指数行情即可计算。`+(value.is_report_period_snapshot?` 真实持仓经济日${value.as_of}，文件披露${publications[0]}至${publications.at(-1)}。只在该报告期末展示，季度前十大以外及非股票资产保留未知；五日采用期末权重代理，不是逐日持仓。`:'');
  }
  function renderReportHistory(){
    const source=window.HISTORICAL_REPORT_INDUSTRY,points=source?.snapshots||[],sector=$('industry-history-sector').value;
    const readiness=window.DAILY_INDUSTRY_READINESS;
    $('industry-history-count').textContent=`一年观察范围内已补${points.length}个真实报告期末，尚未形成逐交易日完整PIT；日期之间不插值、不延用持仓。年报／半年报解析完整股票表，季报仅披露前十大，未披露部分单列。`+(readiness?` 逐日权重就绪：${readiness.strict_daily_pit_ready_windows}/${readiness.observations}个五日窗口；仅有月度／报告期快照不能替代每日权重。`:'');
    $('industry-history-rows').innerHTML=points.map(s=>{const row=s.sector_rows.find(r=>r.label===sector),pub=s.fund_report_details.map(r=>r.published_date).sort();return `<tr><td><button type="button" data-industry-day="${safe(s.as_of)}">${safe(s.as_of)}</button></td><td>${row?.flow_cny==null?'—':signed(Number(row.flow_cny)/1e8,4)}</td><td>${signed(Number(s.unknown_classification.flow_cny)/1e8,4)}</td><td>${s.input_total.etf_count}</td><td>${safe(pub[0])}—${safe(pub.at(-1))}</td><td>期末持仓回溯，非当时可知</td></tr>`}).join('');
    $('industry-history-rows').querySelectorAll('[data-industry-day]').forEach(b=>b.onclick=()=>{const i=data.snapshots.findIndex(s=>s.as_of===b.dataset.industryDay);if(i>=0){date.value=String(i);render();$('sector-section').scrollIntoView({behavior:'smooth'})}});
  }
  function industryAt(i){
    const latest=window.LATEST_INDUSTRY,day=data.snapshots[i].as_of;
    if(latest?.as_of===day)return latest;
    const past=window.DISCLOSED_INDUSTRY_HISTORY?.snapshots.find(r=>r.as_of===day);
    if(past?.included_etf_count){
      const ref=quotes?.sw_reference?.[day];
      const rows=!ref||!useReference?past.sector_rows:past.sector_rows.map(r=>{
        const p=ref[r.sector_index_code];
        return r.index_return_pct==null&&p?{...r,index_return_pct:p.pct,estimated:true}:r;
      });
      return {...past,sector_rows:rows,past:true,weighted_etf_count:past.included_etf_count,index_weight_details:[]};
    }
    return {as_of:day,historical_unavailable:true,sector_rows:(latest?.sector_rows||[]).map(r=>({...r,flow_cny:null,baseline_aum_cny:null,index_return_pct:null,etf_count:0})),included_etf_count:0,candidate_etf_count:latest?.candidate_etf_count||0,input_flow_cny:null,missing:[]};
  }
  function sectorTimeline(label,day){
    const points=window.RADAR_TRENDS?.[label];
    if(!points?.length){loader.trends().then(()=>sectorTimeline(label,day)).catch(loader.error);return}
    let chart=$('sector-timeline');
    if(!chart){$('industry-heatmap').insertAdjacentHTML('afterend','<h3 id="timeline-title"></h3><p>历史披露持仓估算，点击曲线切换观察日。</p><svg id="sector-timeline" viewBox="0 0 1000 200" style="min-height:0"></svg>');chart=$('sector-timeline')}
    const max=Math.max(1,...points.map(p=>Math.abs(p.value))),x=i=>65+920*i/Math.max(1,points.length-1),y=v=>90-v*72/max;
    const selected=points.findIndex(p=>p.as_of===day);
    $('timeline-title').textContent=label+' · 一年滚动五日敞口（亿元）';
    const path=points.map((p,i)=>p.value==null?'':(points[i-1]?.value==null?'M':'L')+x(i)+' '+y(p.value)).join(' ');
    chart.innerHTML=`<path d="M65 90H985" stroke="#c8d3c8"/><path d="${path}" fill="none" stroke="#28755b" stroke-width="2"/>
      <text x="2" y="22">${fmt(max,1)}</text><text x="2" y="165">−${fmt(max,1)}</text>
      <text x="65" y="194">${points[0].as_of}</text><text x="985" text-anchor="end" y="194">${points.at(-1).as_of}</text>`+
      (selected<0?'':`<path d="M${x(selected)} 8v164" stroke="#b57b55" stroke-dasharray="4 3"/>`);
    bindTrendTooltip(chart,points,{left:65,right:985,top:8,bottom:172,x,y,value:p=>p.value,describe:p=>`${p.as_of} · ${safe(label)}<br>${signed(p.value,4)} 亿元 · ${p.count} 只ETF`});
    chart.onclick=e=>{
      const px=new DOMPoint(e.clientX,e.clientY).matrixTransform(chart.getScreenCTM().inverse()).x;
      const point=points[Math.round((px-65)/920*(points.length-1))];
      const i=data.snapshots.findIndex(s=>s.as_of===point?.as_of);
      if(i>=0){date.value=String(i);date.dispatchEvent(new Event('change'))}
    };
  }
  function renderDisclosedHistory(){
    const latest=window.LATEST_INDUSTRY;if(!latest)return;
    const current=industryAt(Number(date.value)),label=$('disclosed-sector').value,pct=v=>v==null?'—':fmt(Number(v),2)+'%';
    const full=window.FULL_REPORT_HISTORY?.snapshots.find(s=>s.as_of===current.as_of);
    if(full){
      let box=$('full-history-reference');
      if(!box){$('disclosed-history-section').insertAdjacentHTML('afterend','<section id="full-history-reference" class="list-section"></section>');box=$('full-history-reference')}
      const known=full.sector_rows.reduce((v,r)=>v+Number(r.flow_cny||0),0);
      box.innerHTML=`<h2>历史完整报告 · 较旧持仓参考估算</h2><p>观察日 ${safe(full.as_of)} · ${full.included_etf_count}只ETF · 已识别基期规模占同日境内参考池 ${pct(full.identified_reference_baseline_aum_pct)}<br>已识别净敞口 ${signed(known/1e8,4)}亿元 · 未知 ${signed(Number(full.unknown_flow_cny)/1e8,4)}亿元</p><p>仅采用每个资金日之前已公布的年报或中报完整持仓，报告期 ${safe(full.weight_date_range.join('、'))}，最老${full.max_weight_age_calendar_days}天。跳过更新的季度前十大披露，因此持仓较完整但较旧，不能称为当日真实持仓。原披露口径保留在上方。</p><details><summary>31行业参考结果和下载</summary><div class="table-wrap"><table><thead><tr><th>行业</th><th>五日净敞口·亿元</th><th>基期规模·亿元</th><th>ETF数</th></tr></thead><tbody>${full.sector_rows.map(r=>`<tr><td>${safe(r.label)}</td><td>${r.flow_cny==null?'—':signed(Number(r.flow_cny)/1e8,4)}</td><td>${r.baseline_aum_cny==null?'—':fmt(Number(r.baseline_aum_cny)/1e8,4)}</td><td>${r.etf_count}</td></tr>`).join('')}</tbody></table></div><p><a href="reports/UNKNOWN_EXPOSURE_AUDIT.md">覆盖改善及限制</a> · <a download href="reports/unknown-exposure-by-etf.csv">原口径逐ETF未知敞口</a> · <a download href="reports/industry-full-report-history.csv">完整报告参考序列CSV</a></p></details>`;
    }
    $('latest-weight-section').hidden=current!==latest;
    $('sw-reference-control')?.remove();
    const values=Object.values(quotes?.sw_reference?.[current.as_of]||{});
    if(values.length){
      const p=values[0];
      $('disclosed-coverage').insertAdjacentHTML('afterend',`<div id="sw-reference-control" class="quote-strip">
        <label><input type="checkbox" id="sw-approx" ${useReference?'checked':''}> 显示事后估算涨跌幅</label>
        <span>${safe(p.missing)} 缺直接收盘点，按 ${safe(p.via)} 收盘点减当日涨跌点反推。仅供回顾，申赎金额不变。</span>
        <a download href="reports/sw-estimated-returns.csv">下载参考值 ↓</a></div>`);
      $('sw-approx').onchange=e=>{useReference=e.target.checked;render()};
    }
    if(loader.trendRequested)sectorTimeline(label,current.as_of);else{let b=$('load-sector-trend');if(!b){$('industry-heatmap').insertAdjacentHTML('afterend','<button id="load-sector-trend">加载一年行业趋势</button>');b=$('load-sector-trend')}b.onclick=()=>{loader.trendRequested=true;sectorTimeline(label,current.as_of);b.hidden=true}}
    document.querySelector('#disclosed-history-section h2').textContent='31行业资金变化 · '+current.as_of+(current===latest?' 最新五日估算':' 历史五日估算');
    if(current.historical_unavailable){
      $('disclosed-coverage').textContent=`该日缺少可用历史持仓，最近观察日 ${latest.as_of}。当前选择 ${current.as_of}：一年历史请切换“跟踪指数”或“单只ETF”；没有用最新权重倒填行业历史。`;
      $('industry-heatmap').innerHTML='';$('disclosed-rows').innerHTML='<tr><td colspan="6">该历史日不提供当前权重行业估算，缺失不按零处理。</td></tr>';
      for(const id of ['disclosed-chart','industry-rate-chart'])$(id).innerHTML='<text x="80" y="160">请选择最新观察日，或切换指数／ETF查看一年历史。</text>';
      $('disclosed-unknown').innerHTML=`<button type="button" id="return-latest-industry">返回最新行业估算 ${safe(latest.as_of)}</button>`;
      $('return-latest-industry').onclick=()=>{date.value=String(data.snapshots.findIndex(s=>s.as_of===latest.as_of));render()};return;
    }
    $('disclosed-coverage').textContent=`最新五日 ${current.dates[1]}—${current.as_of}，基期 ${current.baseline_date}。境内分类候选${current.candidate_etf_count}只，资金输入完整${current.included_etf_count}只；已核实关系且权重可用${current.weighted_etf_count}只、${current.weighted_index_count}个指数。权重经济日期 ${current.weight_date_range.join('／')}，最老${current.max_weight_age_calendar_days}天；权重样本规模覆盖参考池${pct(current.sample_baseline_aum_coverage_pct)}，已识别行业规模覆盖${pct(current.identified_reference_baseline_aum_pct)}。这是指数权重代理估算，并非每日真实ETF持仓或实际股票买卖。`;
    if(current.past){
      $('disclosed-coverage').textContent=`历史披露持仓估算 · ${current.dates[1]} 至 ${current.as_of}，基期 ${current.baseline_date}。纳入 ${current.included_etf_count} / ${current.candidate_etf_count} 只候选 ETF，持仓报告期 ${current.weight_date_range.join('、')}，已识别行业占参考池基期规模 ${pct(current.identified_reference_baseline_aum_pct)}。缺行业点位时保留资金金额。`;
    }
    const field=$('disclosed-sort').value==='return'?'index_return_pct':$('disclosed-sort').value==='ratio'?'flow_ratio_pct':'flow_cny';
    const sorted=[...current.sector_rows].sort((a,b)=>a[field]==null?1:b[field]==null?-1:Number(b[field])-Number(a[field]));
    $('industry-heatmap').innerHTML=sorted.map(r=>`<button type="button" data-heat-sector="${safe(r.label)}" aria-pressed="${r.label===label}" style="background:${r.flow_cny==null?'#f3f3ef':Number(r.flow_cny)>=0?'#e8f1eb':'#f5ebe4'}"><b>${safe(r.label)}</b><span>${r.flow_cny==null?'—':signed(Number(r.flow_cny)/1e8,2)+'亿'}</span></button>`).join('');
    $('industry-heatmap').querySelectorAll('[data-heat-sector]').forEach(b=>b.onclick=()=>drillIndustry(b.dataset.heatSector));
    $('disclosed-rows').innerHTML=sorted.map(r=>`<tr><td><button data-sector-pick="${safe(r.label)}">${safe(r.label)}</button><small>${safe(r.sector_index_code||'行情待补')}</small></td><td>${r.index_return_pct==null?'—':signed(r.index_return_pct)+'%'}</td><td>${r.flow_cny==null?'—':signed(Number(r.flow_cny)/1e8,4)}</td><td>${r.flow_ratio_pct==null?'—':signed(r.flow_ratio_pct,3)+'%'}</td><td>${r.etf_count}</td><td>${safe(current.baseline_date)}—${safe(current.as_of)}</td></tr>`).join('');
    $('disclosed-rows').querySelectorAll('[data-sector-pick]').forEach(b=>b.onclick=()=>drillIndustry(b.dataset.sectorPick));
    if(values.length)sorted.forEach((r,i)=>{if(r.estimated)$('disclosed-rows').rows[i].cells[1].prepend('约 ')});
    const labels={reported_foreign_holdings:"境外持仓",reported_stock_industry_unresolved:"股票行业待核",undisclosed_other_assets_and_rounding:"未披露资产、其他资产及尾差",mapping_unverified_or_nonpassive:'跟踪关系未核实／非被动复制',weight_unavailable:'权重未取得',stock_industry_unknown:'成分行业未知',rounding:'文件尾差（未归一化）'};
    $('disclosed-unknown').textContent=`未分配净敞口 ${signed(Number(current.unknown_flow_cny)/1e8,4)}亿元：`+Object.entries(current.unknown_breakdown).map(([k,v])=>`${labels[k]} ${signed(Number(v.flow_cny)/1e8,4)}亿元`).join('；')+`。另${current.missing.length}只候选因缺历史报告、基期、同日份额／NAV、折算或生命周期状态未纳入。`;
    const good=current.sector_rows.filter(r=>r.flow_cny!=null&&r.index_return_pct!=null&&r.flow_ratio_pct!=null),xl=Math.max(1,...good.map(r=>Math.abs(Number(r.index_return_pct)))),yl=Math.max(1,...good.map(r=>Math.abs(Number(r.flow_ratio_pct)))),maxAum=Math.max(1,...good.map(r=>Number(r.end_aum_cny)));
    const x=v=>500+Number(v)/xl*400,y=v=>280-Number(v)/yl*210;
    let svg='<title>滚动五日行业敞口四象限</title><text x="60" y="28">行业五日涨跌 × 行业敞口率 · 五日估算</text><line x1="70" x2="930" y1="280" y2="280" stroke="#a7b3a8"/><line x1="500" x2="500" y1="55" y2="510" stroke="#a7b3a8"/><text x="80" y="65">逆势加仓</text><text x="780" y="65">趋势确认</text><text x="80" y="520">趋势瓦解</text><text x="780" y="520">获利了结</text><text x="700" y="560">横轴：行业五日涨跌</text><text x="70" y="550">纵轴：五日敞口净流入率</text>';
    for(const r of good){const title=`${r.label}：五日涨跌${signed(r.index_return_pct)}%；敞口${signed(Number(r.flow_cny)/1e8,4)}亿元；敞口率${signed(r.flow_ratio_pct,3)}%；${r.etf_count}只ETF；权重${current.weight_date_range.join('／')}`;svg+=`<circle data-sector-bubble="${safe(r.label)}" tabindex="0" role="button" aria-label="${safe(title)}" cx="${x(r.index_return_pct)}" cy="${y(r.flow_ratio_pct)}" r="${Math.max(3,30*Math.sqrt(Number(r.end_aum_cny)/maxAum))}" fill="${Number(r.flow_cny)>=0?'#5c8c75':'#b88978'}" fill-opacity=".65"><title>${safe(title)}</title></circle>`}
    $('disclosed-chart').setAttribute('viewBox','0 0 1000 590');$('disclosed-chart').innerHTML=svg;
    if(good.some(r=>r.estimated)){
      $('disclosed-chart').querySelector('text').textContent='事后参考 · 横轴含反推收盘点，非当时已知';
      $('disclosed-chart').querySelectorAll('circle').forEach((b,i)=>{
        if(!good[i].estimated)return;
        const title='参考估算 · '+b.getAttribute('aria-label');
        b.setAttribute('aria-label',title);b.querySelector('title').textContent=title;
      });
    }
    if(good.length<31)$('disclosed-coverage').textContent+=' 四象限可画 '+good.length+'/31，缺少涨跌幅或敞口率的行业仅显示已有数据。';
    if(!good.length)$('disclosed-chart').innerHTML='<text x="500" y="280" text-anchor="middle">缺少可比行情或敞口率，请查看下方资金表</text>';
    $('disclosed-chart').querySelectorAll('[data-sector-bubble]').forEach(b=>{b.onclick=()=>drillIndustry(b.dataset.sectorBubble);b.onkeydown=e=>{if(e.key==='Enter')b.click()}});
    const bars=[...current.sector_rows].filter(r=>r.flow_cny!=null).sort((a,b)=>Math.abs(Number(b.flow_cny))-Math.abs(Number(a.flow_cny))).slice(0,10),bound=Math.max(1,...bars.map(r=>Math.abs(Number(r.flow_cny))));
    $('industry-rate-chart').setAttribute('viewBox','0 0 1000 590');$('industry-rate-chart').innerHTML='<title>滚动五日行业敞口绝对值前十</title><text x="60" y="28">行业五日净申赎敞口 · 绝对值前10 · 亿元</text>'+bars.map((r,i)=>`<text x="60" y="${75+i*46}">${safe(r.label)}</text><rect x="250" y="${54+i*46}" width="${Math.abs(Number(r.flow_cny))/bound*440}" height="26" fill="${Number(r.flow_cny)>=0?'#6e9983':'#bb9484'}"/><text x="720" y="${75+i*46}">${signed(Number(r.flow_cny)/1e8,4)}</text>`).join('');
    if($('latest-weight-rows'))$('latest-weight-rows').innerHTML=current.index_weight_details.map(r=>`<tr><td>${safe(r.index_name)}<small>${safe(r.provider+':'+r.index_code)}</small></td><td>${safe(r.weight_date)}</td><td>${r.weight_age_days}天</td><td>${r.etf_codes.length}</td><td>${r.source_kind.startsWith('official')?'官方文件':'第三方历史归档'}</td><td><a href="${safe(r.source)}" target="_blank" rel="noopener">来源</a></td></tr>`).join('');
  }
  function renderSourceAccess(){
    const plan=window.DATA_SOURCE_ACCESS_PLAN;
    if(!plan){$('source-access-count').textContent='来源与权限清单尚未载入。';return}
    $('source-access-count').textContent=`文档核对 ${plan.checked_on}；${plan.sources.length}类来源已区分数据粒度、账号权限与费用。未购买或取得任何付费数据；价格不是适用报价。`;
    $('source-access-rows').innerHTML=plan.sources.map(r=>`<tr><td><a href="${safe(r.source)}" target="_blank" rel="noopener noreferrer">${safe(r.provider)}</a></td><td>${safe(r.granularity)}</td><td>${safe(r.permission)}</td><td>${safe(r.fee)}</td><td>${safe(r.fit)}<small>${safe(r.status)}</small></td></tr>`).join('');
    const request=plan.requirements;
    $('source-access-requirements').textContent=`需确认的权重范围 ${request.weight_range.join('—')}，共${request.required_date_count}个数据日期（含首窗基期）。询价清单有${request.verified_index_identities_in_request}个当前已核实、非增强基准的指数身份，含境外和非股票，按资产分单；并非都进入申万31行业。还需完整快照标记、权重单位、证券市场身份、经济日、原始发布时间、修订与历史映射有效期。`;
    const archive=window.ARCHIVE_WEIGHT_COVERAGE;
    if(archive){$('archive-weight-count').textContent=`实际补到${archive.index_count}个指数、${archive.snapshot_count}份历史日期快照，${archive.first_date}—${archive.last_date}。另${archive.source_errors}项请求暂缓，不能认定来源无数据；主要为月末／调样日，不按逐日全量计数。原始发布时间与上游身份未完备，严格PIT仍未通过。`;
      $('archive-weight-rows').innerHTML=archive.records.map(r=>`<tr><td>${safe(r.provider+':'+r.index_code)}</td><td>${r.snapshot_count}</td><td>${safe(r.first_date)}—${safe(r.last_date)}</td><td>${r.exact_required_dates_available}/${archive.required_date_count}</td><td>${r.five_day_windows_with_all_weight_dates}</td></tr>`).join('')}
  }
  (viewsData.sector_taxonomy||[]).forEach(s=>$('industry-history-sector').add(new Option(s,s)));
  $('industry-history-sector').onchange=renderReportHistory;
  (viewsData.sector_taxonomy||[]).forEach(s=>$('disclosed-sector').add(new Option(s,s)));
  $('disclosed-sector').onchange=()=>drillIndustry($('disclosed-sector').value);
  $('disclosed-sort').onchange=renderDisclosedHistory;
  function renderEventMonitor(){
    const monitor=window.EVENT_MONITOR;if(!$('event-monitor-count'))return;
    if(!monitor){$('event-monitor-count').textContent='尚无本轮公告检查记录；不代表没有关键事件。';return}
    const pending=monitor.events.filter(e=>e.verification!=='confirmed'),structural=pending.filter(e=>e.kind!=='subscription_status');
    $('event-monitor-count').textContent=`公告检查 ${monitor.checked_codes}/${monitor.requested_codes}个ETF代码 · ${monitor.scan_start}—${monitor.scan_end} · ${structural.length}条结构／生命周期候选待核，另${pending.length-structural.length}条运营安排候选。未来公告按生效日处理；待核不直接改数。`;
    const labels={delisting:'终止上市',last_operation_date:'最后运作日',tracking_index_change:'跟踪指数变更',index_methodology_change:'指数方法／名称',share_conversion:'份额折算',subscription_status:'申赎安排',cash_dividend:'现金分红'};
    const rows=[...monitor.events].sort((a,b)=>(a.kind==='subscription_status')-(b.kind==='subscription_status')||(b.effective_date||'').localeCompare(a.effective_date||''));
    $('event-monitor-rows').innerHTML=rows.slice(0,20).map(e=>`<tr><td>${safe(e.etf_name||e.etf_code)}<small>${safe(e.etf_code)}</small></td><td>${safe(labels[e.kind]||e.kind)}</td><td>${safe(e.effective_date||'日期待核')}</td><td>${e.verification==='confirmed'?(e.effective_date>data.snapshots[Number(date.value)].as_of?'已核实 · 尚未生效':'已核实'):'待核实'}</td><td><a href="${safe(e.source)}" target="_blank" rel="noopener">公告原文</a></td></tr>`).join('');
  }
  async function render(){
    const request=++renderRequest;
    try{await loader.prepare(viewState,Number(date.value));if(request!==renderRequest)return;
      renderLoaded();loader.ready();
    }catch(e){loader.error(e)}
  }
  function renderLoaded(){const s=data.snapshots[Number(date.value)],groups=filtered(s),good=groups.filter(g=>g.complete),flow=good.reduce((n,g)=>n+g.net_flow_cny,0),aum=good.reduce((n,g)=>n+g.end_aum_cny,0);
    current=groups;$('window').textContent=`基期 ${s.baseline_date} · 资金窗口 ${s.dates[1]}—${s.as_of}（5 个交易日）`;
    $('prev').disabled=Number(date.value)<=0;$('next').disabled=Number(date.value)>=data.snapshots.length-1;
    $('stats').innerHTML=`<div class="stat"><small>本日输入完整组</small><b>${s.complete_groups} / ${s.groups.length}</b></div><div class="stat"><small>当前筛选可绘制</small><b>${good.length}</b></div><div class="stat"><small>筛选净流入 · 亿元</small><b class="${color(flow)}">${signed(flow/1e8)}</b></div><div class="stat"><small>筛选期末规模 · 亿元</small><b>${fmt(aum/1e8)}</b></div>`;
    if(viewState.view==='index'){chart(groups);list(groups)}else if(viewState.view==='etf'){renderEtfs()}else{renderDisclosedHistory()}
    renderNavigation();
    if(loader.active.has('cross'))renderViews();if(loader.active.has('mapping'))renderMappings();if(loader.active.has('attribution'))renderAttribution();if(loader.active.has('events'))renderEventMonitor();const chosen=groups.find(g=>g.index_code===selected)||good[0]||groups[0];if(viewState.view==='index'&&chosen)select(chosen,false);else{selected=null;$('detail').textContent='当前路径没有满足筛选条件的指数；缺失与无可用指数关系仍在贡献分解中列示。'}
  }
  for(const el of [date,kind,quadrant,only])el.onchange=render;
  $('focus').onchange=render;$('sector-filter').onchange=render;
  search.oninput=render; $('etf-kind').onchange=renderEtfs; $('etf-search').oninput=renderEtfs;
  $('crossborder-filter').onchange=renderViews;
  document.querySelectorAll('[data-main-view]').forEach(b=>b.onclick=()=>changeView(b.dataset.mainView,true));
  $('drill-selected-indices').onclick=()=>drillIndustry($('disclosed-sector').value,'index');
  $('drill-selected-etfs').onclick=()=>drillIndustry($('disclosed-sector').value,'etf');
  document.querySelectorAll('[data-open-view]').forEach(a=>a.onclick=()=>changeView(a.dataset.openView,true));
  $('prev').onclick=()=>{date.value=String(Number(date.value)-1);render()};$('next').onclick=()=>{date.value=String(Number(date.value)+1);render()};
  document.querySelectorAll('th button[data-sort]').forEach(el=>el.onclick=()=>{const key=el.dataset.sort;if(sortKey===key)descending=!descending;else{sortKey=key;descending=!['name','class'].includes(key)}list(current)});
  const hashView=()=>({'#disclosed-history-section':'industry','#index-quadrant':'index','#list-section':'index','#detail-section':'index','#etf-flow-section':'etf'})[window.location.hash];
  if(hashView())viewState.view=hashView();
  window.addEventListener('hashchange',()=>{const view=hashView();if(view&&view!==viewState.view)changeView(view,true)});
  loader.observe({mapping:renderMappings,cross:renderViews,attribution:renderAttribution,events:renderEventMonitor,full:()=>renderDisclosedHistory(),weights:()=>renderDisclosedHistory(),source:renderSourceAccess,sw:renderSwExposure});
  render();
})();

