"""One-time UI migration; keep original local source files as audit evidence."""
from pathlib import Path
import shutil
ROOT=Path(__file__).resolve().parent.parent
def main():
    backup=ROOT/'backend/strategy-migration-backup';backup.mkdir(exist_ok=True)
    for name in ('real-radar.js','real-radar.html'):
        if not (backup/name).exists():shutil.copy2(ROOT/name,backup/name)
    path=ROOT/'real-radar.js';text=path.read_text(encoding='utf8')
    start=text.index('  function renderDisclosedHistory(){');end=text.index('  function renderSourceAccess(){',start)
    renderer=r'''  function industryAt(i){
    const latest=window.LATEST_INDUSTRY,day=data.snapshots[i].as_of;
    if(latest?.as_of===day)return latest;
    return {as_of:day,historical_unavailable:true,sector_rows:(latest?.sector_rows||[]).map(r=>({...r,flow_cny:null,baseline_aum_cny:null,index_return_pct:null,etf_count:0})),included_etf_count:0,candidate_etf_count:latest?.candidate_etf_count||0,input_flow_cny:null,missing:[]};
  }
  function renderDisclosedHistory(){
    const latest=window.LATEST_INDUSTRY;if(!latest)return;
    const current=industryAt(Number(date.value)),label=$('disclosed-sector').value,pct=v=>v==null?'—':fmt(Number(v),2)+'%';
    if(current.historical_unavailable){
      $('disclosed-coverage').textContent=`行业估算仅展示最新观察日 ${latest.as_of}。当前选择 ${current.as_of}：一年历史请切换“跟踪指数”或“单只ETF”；没有用最新权重倒填行业历史。`;
      $('industry-heatmap').innerHTML='';$('disclosed-rows').innerHTML='<tr><td colspan="6">该历史日不提供当前权重行业估算，缺失不按零处理。</td></tr>';
      for(const id of ['disclosed-chart','industry-rate-chart'])$(id).innerHTML='<text x="80" y="160">请选择最新观察日，或切换指数／ETF查看一年历史。</text>';
      $('disclosed-unknown').innerHTML=`<button type="button" id="return-latest-industry">返回最新行业估算 ${safe(latest.as_of)}</button>`;
      $('return-latest-industry').onclick=()=>{date.value=String(data.snapshots.findIndex(s=>s.as_of===latest.as_of));render()};return;
    }
    $('disclosed-coverage').textContent=`最新五日 ${current.dates[1]}—${current.as_of}，基期 ${current.baseline_date}。境内分类候选${current.candidate_etf_count}只，资金输入完整${current.included_etf_count}只；已核实关系且权重可用${current.weighted_etf_count}只、${current.weighted_index_count}个指数。权重经济日期 ${current.weight_date_range.join('／')}，最老${current.max_weight_age_calendar_days}天；权重样本规模覆盖参考池${pct(current.sample_baseline_aum_coverage_pct)}，已识别行业规模覆盖${pct(current.identified_reference_baseline_aum_pct)}。这是指数权重代理估算，并非每日真实ETF持仓或实际股票买卖。`;
    const field=$('disclosed-sort').value==='return'?'index_return_pct':$('disclosed-sort').value==='ratio'?'flow_ratio_pct':'flow_cny';
    const sorted=[...current.sector_rows].sort((a,b)=>a[field]==null?1:b[field]==null?-1:Number(b[field])-Number(a[field]));
    $('industry-heatmap').innerHTML=sorted.map(r=>`<button type="button" data-heat-sector="${safe(r.label)}" aria-pressed="${r.label===label}" style="background:${r.flow_cny==null?'#f3f3ef':Number(r.flow_cny)>=0?'#e8f1eb':'#f5ebe4'}"><b>${safe(r.label)}</b><span>${r.flow_cny==null?'—':signed(Number(r.flow_cny)/1e8,2)+'亿'}</span></button>`).join('');
    $('industry-heatmap').querySelectorAll('[data-heat-sector]').forEach(b=>b.onclick=()=>drillIndustry(b.dataset.heatSector));
    $('disclosed-rows').innerHTML=sorted.map(r=>`<tr><td><button data-sector-pick="${safe(r.label)}">${safe(r.label)}</button><small>${safe(r.sector_index_code||'行情待补')}</small></td><td>${r.index_return_pct==null?'—':signed(r.index_return_pct)+'%'}</td><td>${r.flow_cny==null?'—':signed(Number(r.flow_cny)/1e8,4)}</td><td>${r.flow_ratio_pct==null?'—':signed(r.flow_ratio_pct,3)+'%'}</td><td>${r.etf_count}</td><td>${safe(current.baseline_date)}—${safe(current.as_of)}</td></tr>`).join('');
    $('disclosed-rows').querySelectorAll('[data-sector-pick]').forEach(b=>b.onclick=()=>drillIndustry(b.dataset.sectorPick));
    const labels={mapping_unverified_or_nonpassive:'跟踪关系未核实／非被动复制',weight_unavailable:'权重未取得',stock_industry_unknown:'成分行业未知',rounding:'文件尾差（未归一化）'};
    $('disclosed-unknown').textContent=`未分配净敞口 ${signed(Number(current.unknown_flow_cny)/1e8,4)}亿元：`+Object.entries(current.unknown_breakdown).map(([k,v])=>`${labels[k]} ${signed(Number(v.flow_cny)/1e8,4)}亿元`).join('；')+`。另${current.missing.length}只候选因缺基期、同日份额／NAV、折算或生命周期状态未纳入。`;
    const good=current.sector_rows.filter(r=>r.flow_cny!=null&&r.index_return_pct!=null&&r.flow_ratio_pct!=null),xl=Math.max(1,...good.map(r=>Math.abs(Number(r.index_return_pct)))),yl=Math.max(1,...good.map(r=>Math.abs(Number(r.flow_ratio_pct)))),maxAum=Math.max(1,...good.map(r=>Number(r.end_aum_cny)));
    const x=v=>500+Number(v)/xl*400,y=v=>280-Number(v)/yl*210;
    let svg='<title>最新五日行业敞口四象限（指数权重估算）</title><text x="60" y="28">行业五日涨跌 × 行业敞口率 · 最新权重估算</text><line x1="70" x2="930" y1="280" y2="280" stroke="#a7b3a8"/><line x1="500" x2="500" y1="55" y2="510" stroke="#a7b3a8"/><text x="80" y="65">逆势加仓</text><text x="780" y="65">趋势确认</text><text x="80" y="520">趋势瓦解</text><text x="780" y="520">获利了结</text><text x="700" y="560">横轴：行业五日涨跌</text><text x="70" y="550">纵轴：五日敞口净流入率</text>';
    for(const r of good){const title=`${r.label}：五日涨跌${signed(r.index_return_pct)}%；敞口${signed(Number(r.flow_cny)/1e8,4)}亿元；敞口率${signed(r.flow_ratio_pct,3)}%；${r.etf_count}只ETF；权重${current.weight_date_range.join('／')}`;svg+=`<circle data-sector-bubble="${safe(r.label)}" tabindex="0" role="button" aria-label="${safe(title)}" cx="${x(r.index_return_pct)}" cy="${y(r.flow_ratio_pct)}" r="${Math.max(3,30*Math.sqrt(Number(r.end_aum_cny)/maxAum))}" fill="${Number(r.flow_cny)>=0?'#5c8c75':'#b88978'}" fill-opacity=".65"><title>${safe(title)}</title></circle>`}
    $('disclosed-chart').setAttribute('viewBox','0 0 1000 590');$('disclosed-chart').innerHTML=svg;
    $('disclosed-chart').querySelectorAll('[data-sector-bubble]').forEach(b=>{b.onclick=()=>drillIndustry(b.dataset.sectorBubble);b.onkeydown=e=>{if(e.key==='Enter')b.click()}});
    const bars=[...current.sector_rows].filter(r=>r.flow_cny!=null).sort((a,b)=>Math.abs(Number(b.flow_cny))-Math.abs(Number(a.flow_cny))).slice(0,10),bound=Math.max(1,...bars.map(r=>Math.abs(Number(r.flow_cny))));
    $('industry-rate-chart').setAttribute('viewBox','0 0 1000 590');$('industry-rate-chart').innerHTML='<title>最新五日行业敞口绝对值前十</title><text x="60" y="28">行业五日净申赎敞口 · 绝对值前10 · 亿元</text>'+bars.map((r,i)=>`<text x="60" y="${75+i*46}">${safe(r.label)}</text><rect x="250" y="${54+i*46}" width="${Math.abs(Number(r.flow_cny))/bound*440}" height="26" fill="${Number(r.flow_cny)>=0?'#6e9983':'#bb9484'}"/><text x="720" y="${75+i*46}">${signed(Number(r.flow_cny)/1e8,4)}</text>`).join('');
    if($('latest-weight-rows'))$('latest-weight-rows').innerHTML=current.index_weight_details.map(r=>`<tr><td>${safe(r.index_name)}<small>${safe(r.provider+':'+r.index_code)}</small></td><td>${safe(r.weight_date)}</td><td>${r.weight_age_days}天</td><td>${r.etf_codes.length}</td><td>${r.source_kind.startsWith('official')?'官方文件':'第三方历史归档'}</td><td><a href="${safe(r.source)}" target="_blank" rel="noopener">来源</a></td></tr>`).join('');
  }
'''
    text=text[:start]+renderer+text[end:]
    text=text.replace('primary=window.DISCLOSED_INDUSTRY_HISTORY?.snapshots[i]','primary=industryAt(i)')
    text=text.replace("const industry=window.DISCLOSED_INDUSTRY_HISTORY?.snapshots.find(s=>s.as_of===n.day);","const industry=industryAt(Number(date.value));")
    text=text.replace("date.value=String(Math.max(0,data.snapshots.findLastIndex(s=>s.groups.some(g=>g.complete))));","date.value=String(Math.max(0,data.snapshots.findIndex(s=>s.as_of===window.LATEST_INDUSTRY?.as_of)));")
    text=text.replace("title='全行业资金观察'","title='最新五日行业估算'")
    text=text.replace("${primary?.included_etf_count||0}只ETF（去重） / ${primary?.candidate_etf_count||0}只采集候选","资金可算${primary?.included_etf_count||0}只，权重可用${primary?.weighted_etf_count||0}只ETF / ${primary?.candidate_etf_count||0}只境内候选")
    text=text.replace("renderWeightedIndustry();renderReportHistory();","renderWeightedIndustry();")
    path.write_text(text,encoding='utf8')
    from bs4 import BeautifulSoup
    path=ROOT/'real-radar.html';doc=BeautifulSoup(path.read_text(encoding='utf8'),'html.parser')
    for script in doc.find_all('script',src=True):
        if script['src'] in ('data/generated/disclosed-industry-history.js','data/generated/industry-drilldown.js'):
            script['src']='data/generated/latest-industry-estimate.js' if 'disclosed' in script['src'] else 'data/generated/latest-industry-drilldown.js'
    for id in ('sector-section','industry-history-section','source-access-section'):doc.find(id=id)['hidden']=''
    panel=doc.find(id='disclosed-history-section');panel.find('h2').string='31行业资金变化 · 最新五日估算'
    note=panel.find('p',class_='view-note');note.string='每只ETF先按份额变化×同日日终NAV计算五日申赎，再使用最近可用的完整指数成分权重拆到申万31行业。权重日期不晚于观察日；同一权重用于整个五日窗口。指数权重代理ETF持仓，现金及跟踪差异未完全覆盖；未知不归一化，不能解释为真实股票买卖或资金转账。行业仅展示最新观察日；一年历史保留ETF和指数组。'
    for id,label in [('disclosed-chart','最新行业四象限估算'),('industry-rate-chart','最新五日行业资金敞口前十')]:doc.find(id=id)['aria-label']=label
    for a in panel.find_all('a',href=True):
        if 'industry-disclosed-history.csv' in a['href']:a['href']='reports/latest-industry-results.csv';a.string='下载最新行业估算CSV'
        if 'DISCLOSED_INDUSTRY_HISTORY.md' in a['href']:a['href']='reports/LATEST_INDUSTRY_ESTIMATE_AUDIT.md';a.string='最新权重估算方法与覆盖'
    if not doc.find(id='latest-weight-section'):
        block=BeautifulSoup('<details id="latest-weight-section"><summary>逐指数权重日期、来源及覆盖ETF</summary><div class="table-wrap"><table><thead><tr><th>指数</th><th>权重经济日期</th><th>账龄</th><th>覆盖ETF</th><th>来源等级</th><th>证据</th></tr></thead><tbody id="latest-weight-rows"></tbody></table></div></details>','html.parser');panel.append(block)
    path.write_text(str(doc),encoding='utf8')
    print('Latest industry UI migrated; original sources retained in backend/strategy-migration-backup')
if __name__=='__main__':main()
