"""Attribution review states are independent of financial input writes."""
import json,re
from .core import save,now,sha
from .attribution import generate,markdown
from .model_gateway import ModelGateway
def validate_hypotheses(value,facts,news):
    items=value.get('hypotheses')
    if not isinstance(items,list) or len(items)>4:raise ValueError('原因假设数量或格式不合格')
    by_id={r['id']:r for r in facts['sectors']};sources={r['id']:r for r in news};result=[]
    for item in items:
        if not isinstance(item,dict):raise ValueError('原因格式无效')
        fid=item.get('fact_id');ids=item.get('news_ids');reason=item.get('reason','')
        if fid not in by_id or not isinstance(ids,list) or not ids or any(n not in sources for n in ids):raise ValueError('假设引用了不存在的事实或资料')
        if not isinstance(reason,str) or not 8<=len(reason)<=500:raise ValueError('原因文本长度不合格')
        if re.search(r'\d|[一二三四五六七八九十百千万亿]+(?:亿元|万元|%)',reason):raise ValueError('原因文本包含未受控数字，数字应使用事实字段')
        if not any(w in reason for w in ('可能','尚不能','待核','仍需')):raise ValueError('原因需明确假设性质')
        if any(by_id[fid]['sector'] not in sources[n]['sectors'] for n in ids):raise ValueError('资料行业与事实不对应')
        result.append({'fact_id':fid,'news_ids':list(dict.fromkeys(ids)),'reason':reason})
    return result
def draft(review,use_model=False):
    facts=generate(review.root);rows=review.all('news')
    eligible=[r for r in rows if r['status']=='reviewed' and facts['dates'][1]<=r['published_date']<=facts['as_of']]
    candidates=[r for r in rows if r['status']=='needs_review' and facts['dates'][1]<=r['published_date']<=facts['as_of']]
    for r in eligible:
        if sha((review.root/r['raw_path']).read_bytes())!=r['sha256']:raise ValueError('已审核资料原文发生变化')
    packet={'as_of':facts['as_of'],'facts':[{k:r[k] for k in ('id','sector','day_flow_cny','five_day_flow_cny','five_day_return_pct')} for r in facts['sectors']],
        'news':[{k:r[k] for k in ('id','title','quote','published_date','sectors','url')} for r in eligible[:8]]}
    if use_model:
        if not packet['news']:raise ValueError('尚无窗口内已审核新闻，先补充并复核证据')
        hypotheses=validate_hypotheses(ModelGateway().hypotheses(packet),facts,eligible[:8])
    else:
        values=[{'fact_id':'sector:'+r['sectors'][0],'news_ids':[r['id']],
            'reason':'窗口内报道涉及该行业，可作为关注度变化的可能背景；仍需结合主要贡献ETF及后续披露核实申赎动机。'} for r in eligible[:4]]
        hypotheses=validate_hypotheses({'hypotheses':values},facts,eligible)
    item=review.put('attribution',{'status':'needs_review','mode':'model' if use_model else 'rules','as_of':facts['as_of'],
        'facts_version':facts['version'],'facts':facts,'hypotheses':hypotheses,'news':eligible[:8] if use_model else eligible,
        'unreviewed_news_count':len(candidates),'created_at':now(),'note':'贡献为资金计算分解，原因均为待审假设。当前草稿尚未发布。'})
    text=markdown(facts)+'\n\n## 待审背景与假设\n\n'
    for r in candidates:
        text+='- 待复核背景 ['+r['title'].replace('[','').replace(']','')+']('+r['url']+')，'+r['published_date']+'，关联行业 '+ '、'.join(r['sectors'])+'。未参与原因结论。\n'
    for h in hypotheses:
        text+='- '+h['fact_id']+' '+h['reason']+'\n'
    (review.root/'reports/DAILY_ATTRIBUTION_REVIEW.md').write_text(text,encoding='utf8')
    return item
def publish(review,data):
    item=review.get('attribution',data['id'])
    if item['status']!='needs_review':raise ValueError('该日报已处理')
    if data.get('confirmation')!='确认发布 '+item['as_of'] or not data.get('reviewer','').strip() or not data.get('checked'):
        raise ValueError('需复核人确认数字、证据与假设，并输入确认发布及日期')
    current=generate(review.root)
    if current['version']!=item['facts_version']:raise ValueError('数据已更新，请重新生成日报草稿')
    for old in item['news']:
        latest=review.get('news',old['id'])
        if latest['status']!='reviewed' or latest['updated_at']!=old['updated_at'] or sha((review.root/old['raw_path']).read_bytes())!=old['sha256']:
            raise ValueError('资料版本或审核状态已变化，请重新生成')
    if 'hypotheses' in data:
        item['hypotheses']=validate_hypotheses({'hypotheses':data['hypotheses']},item['facts'],item['news'])
    item.update(status='published',reviewer=data['reviewer'].strip(),published_at=now())
    save(review.store/'published'/(item['id']+'.json'),item);review.put('attribution',item)
    summary={'as_of':item['as_of'],'version':item['facts_version'],'narrative':item['facts']['narrative'],
        'hypotheses':item['hypotheses'],'news':[{k:r[k] for k in ('id','url','title','quote','published_date')} for r in item['news']],
        'reviewer':item['reviewer'],'published_at':item['published_at'],'status':'published'}
    save(review.backend/'agent-published-attribution.json',summary)
    (review.root/'data/generated/agent-published-attribution.js').write_text('window.PUBLISHED_ATTRIBUTION='+json.dumps(summary,ensure_ascii=False)+';',encoding='utf8')
    text=markdown(item['facts'])+'\n\n## 人工审核的原因假设\n\n';by_id={r['id']:r for r in item['news']}
    for h in item['hypotheses']:
        text+='- '+h['fact_id'].split(':',1)[1]+'。'+h['reason']+' '+ ' '.join('['+by_id[n]['title'].replace('[','').replace(']','')+']('+by_id[n]['url']+')' for n in h['news_ids'])+'\n'
    if not item['hypotheses']:text+='尚无有来源的原因假设，本次仅发布数字事实。\n'
    text+='\n复核人 '+item['reviewer']+'。发布时间 '+item['published_at']+'。\n'
    (review.root/'reports/DAILY_ATTRIBUTION_PUBLISHED.md').write_text(text,encoding='utf8');return summary
