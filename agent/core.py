"""Evidence, proposals and explicit human approval. No model can invoke apply."""
import base64, hashlib, io, json, re, sqlite3, uuid
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

def now():return datetime.now(timezone.utc).isoformat()
def sha(data):return hashlib.sha256(data).hexdigest()
def read(path):return json.loads(path.read_text(encoding='utf8'))
def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf8');temp.replace(path)

class Review:
    def __init__(self,root):
        self.root=Path(root);self.backend=self.root/'backend';self.store=self.root/'agent-data'
        self.store.mkdir(exist_ok=True)
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS records(id TEXT,kind TEXT,payload TEXT,PRIMARY KEY(kind,id))')
    @contextmanager
    def db(self):
        con=sqlite3.connect(self.store/'workflow.sqlite',timeout=30)
        try:
            with con:yield con
        finally:con.close()
    def put(self,kind,value):
        value={**value,'id':value.get('id') or uuid.uuid4().hex,'updated_at':now()}
        with self.db() as db:db.execute('INSERT OR REPLACE INTO records VALUES(?,?,?)',(value['id'],kind,json.dumps(value,ensure_ascii=False)))
        return value
    def all(self,kind):
        with self.db() as db:return [json.loads(r[0]) for r in db.execute('SELECT payload FROM records WHERE kind=? ORDER BY rowid DESC',(kind,))]
    def get(self,kind,key):
        if not re.fullmatch('[a-f0-9]{32}',key):raise ValueError('无效编号')
        with self.db() as db:r=db.execute('SELECT payload FROM records WHERE kind=? AND id=?',(kind,key)).fetchone()
        if not r:raise ValueError('记录不存在')
        return json.loads(r[0])
    def ledger(self):return read(self.backend/'etf-index-sector-ledger.json')['records']
    def fingerprint(self,code):
        r=next(r for r in self.ledger() if r['etf_code']==code)
        return sha(json.dumps({k:r.get(k) for k in ('index_code','index_identity','verification_status','effective_from','mapping_source')},sort_keys=True).encode())
    def catalog(self):
        result={}
        for r in read(self.backend/'all-index-catalog.json')['records']:
            points=r.get('points',[])
            if not points:continue
            p=points[-1];names=list({n for n in (p.get('indexNameCnAll'),p.get('indexNameCn')) if n})
            result['CSI:'+r['code']]={'provider':'CSI','index_code':r['code'],'names':names,'source':r.get('source'),'proof':p}
        for r in self.ledger():
            key=(r.get('index_identity') or {}).get('matching_key')
            if key and r['verification_status']=='verified' and key.startswith('CNI:'):
                result.setdefault(key,{'provider':'CNI','index_code':r['index_code'],'names':[r['index_name']],
                    'source':r.get('mapping_source'),'proof':{'etf_code':r['etf_code'],'status':'existing_verified_relationship'}})
        return result
    def audit(self):
        ledger=self.ledger();rows=[]
        for r in ledger:
            if r['verification_status'] in ('pending','unmatched') or r.get('mapping_conflict'):
                rows.append({'code':r['etf_code'],'name':r['name'],'kind':'mapping',
                    'reason':(r.get('pending_review') or {}).get('reason_zh') or r.get('relation_note') or '跟踪关系待核'})
        for r in read(self.backend/'nav-pending-audit.json')['records']:
            rows.append({'code':r['code'],'name':'','kind':'NAV','reason':r['status']+' '+r['date']})
        gaps=read(self.backend/'radar-data-gaps-latest.json')
        for r in gaps['incomplete_groups']:
            rows.append({'code':r['index_code'],'name':r['index_name'],'kind':'index_price','reason':'、'.join(r['reasons'])})
        return {'as_of':gaps['as_of'],'rows':rows,'counts':{k:sum(r['kind']==k for r in rows) for k in ('mapping','NAV','index_price')},
            'rule':'资金计算、缺行情、映射证据分开排查。缺失不推断停牌，行业通过成分权重分配。'}
    def upload(self,data):
        raw=base64.b64decode(data['content'],validate=True)
        if not raw or len(raw)>8*1024*1024:raise ValueError('文件需非空且不超过8MB')
        suffix=Path(data.get('name','')).suffix.lower()
        if suffix not in ('.txt','.md','.pdf'):raise ValueError('仅支持 TXT、Markdown 和文字型 PDF')
        if suffix=='.pdf':
            from PyPDF2 import PdfReader
            doc=PdfReader(io.BytesIO(raw))
            if len(doc.pages)>100:raise ValueError('PDF超过100页，请上传相关公告页')
            text='\n'.join(p.extract_text() or '' for p in doc.pages)
        else:text=raw.decode('utf-8-sig')
        if len(text.strip())<15:raise ValueError('未提取到足够文字，扫描PDF请先提供可核对的文字稿')
        url=data.get('source_url','').strip();parts=urlsplit(url)
        if parts.scheme not in ('https','http') or not parts.netloc:raise ValueError('请提供原公告或发行人资料网址')
        key=uuid.uuid4().hex;path=self.store/'evidence'/(key+suffix);path.parent.mkdir(exist_ok=True);path.write_bytes(raw)
        evidence={'id':key,'name':Path(data['name']).name,'sha256':sha(raw),'text':text[:300000],
            'path':str(path.relative_to(self.root)),'source_url':url,'uploaded_at':now(),
            'source_status':'user_supplied_not_independently_downloaded'}
        value=self.put('evidence',evidence)
        return {k:v for k,v in value.items() if k!='text'}
    def propose(self,data):
        evidence=self.get('evidence',data['evidence_id']);text=evidence['text'];code=data.get('etf_code','').strip()
        ledger={r['etf_code']:r for r in self.ledger()}
        if code not in ledger:raise ValueError('请选择台账中存在的ETF代码')
        key=data.get('index_key','').strip().upper();catalog=self.catalog()
        # Text can suggest an exact target, never guess from the ETF's name.
        if not key:
            choices=[k for k,v in catalog.items() if any(n in text and re.search(r'(?:标的指数|跟踪指数|跟踪标的)\s*[为是：:]?\s*'+re.escape(n),text) for n in v['names'])]
            if len(choices)==1:key=choices[0]
            else:raise ValueError('标的未能唯一匹配，请从正式目录选择并核对公告')
        if key not in catalog:raise ValueError('当前目录仅支持已知中证、国证标的，其他提供方请保留人工复核')
        target=catalog[key];checks=[]
        checks.append({'name':'ETF代码出现在资料中','ok':bool(re.search(r'(?<!\d)'+re.escape(code)+r'(?!\d)',text))})
        mentioned={c for c in re.findall(r'(?<!\d)\d{6}(?!\d)',text) if c in ledger}
        checks.append({'name':'资料未同时混入其他ETF代码','ok':mentioned=={code}})
        declarations=[m.group(0) for n in target['names'] for m in re.finditer(r'(?:标的指数|跟踪指数|跟踪标的)\s*[为是：:]?\s*'+re.escape(n),text)]
        checks.append({'name':'资料明确声明该跟踪标的','ok':bool(declarations)})
        checks.append({'name':'目录候选有来源记录','ok':bool(target['source'])})
        effective=data.get('effective_from','');date.fromisoformat(effective)
        published=data.get('published_date','');date.fromisoformat(published)
        latest=read(self.backend/'rolling-radar-5d.json')['snapshots'][-1]['as_of']
        checks.append({'name':'发布日期与生效日期不晚于当前数据日','ok':published<=latest and effective<=latest})
        checks.append({'name':'ETF当前未清算或退市','ok':ledger[code].get('lifecycle_status') not in ('delisted','liquidating')})
        checks.append({'name':'属于本阶段股票型被动跟踪范围','ok':ledger[code].get('asset_bucket') in ('domestic_equity','crossborder_equity') and ledger[code].get('relation_type')!='enhanced_benchmark'})
        prior=self.backend/'human-approved-mappings.json'
        latest_review=read(prior)['records'] if prior.exists() else []
        checks.append({'name':'未与已有人工生效区间倒序冲突','ok':not any(r['etf_code']==code and r['effective_from']>=effective for r in latest_review)})
        registry=self.backend/'critical-event-registry.json'
        events=read(registry)['events'] if registry.exists() else []
        checks.append({'name':'不存在后续已确认的跟踪变更冲突','ok':not any(r['etf_code']==code and r['kind']=='tracking_index_change' and r['status']=='confirmed' and r.get('effective_date','')>=effective for r in events)})
        value={'status':'needs_confirmation' if all(c['ok'] for c in checks) else 'needs_evidence','etf_code':code,
            'evidence_id':evidence['id'],'source':evidence['source_url'],'evidence_sha256':evidence['sha256'],
            'target':target,'effective_from':effective,'published_date':published,'checks':checks,
            'excerpts':declarations,'before':ledger[code],'before_fingerprint':self.fingerprint(code),
            'note':'规则只核对文本、目录与日期。上传资料真实性、正确生效日、收益/币种版本需人工确认。'}
        return self.put('proposal',value)
    def approve(self,key,data):
        p=self.get('proposal',key)
        if p['status']!='needs_confirmation':raise ValueError('该建议尚不满足确认条件或已处理')
        if data.get('confirmation')!='确认更新 '+p['etf_code']:raise ValueError('确认文字不匹配')
        if not data.get('reviewer','').strip():raise ValueError('请填写复核人')
        if not data.get('evidence_reviewed'):raise ValueError('请确认已核对原公告、版本和日期')
        if self.fingerprint(p['etf_code'])!=p['before_fingerprint']:raise ValueError('映射已变更，请重新核验')
        e=self.get('evidence',p['evidence_id'])
        if sha((self.root/e['path']).read_bytes())!=p['evidence_sha256']:raise ValueError('证据文件已变化')
        p.update(status='approved_queued',reviewer=data['reviewer'].strip(),approved_at=now())
        return self.put('proposal',p)
    def reject(self,key):
        p=self.get('proposal',key)
        if p['status'] not in ('needs_confirmation','needs_evidence'):raise ValueError('该记录不能驳回')
        p['status']='rejected';return self.put('proposal',p)
