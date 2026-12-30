"""Run existing builders with a rollback snapshot after explicit approval."""
import json,shutil,subprocess,sys,threading
from pathlib import Path
from .core import save,now

SCRIPTS=['build_mapping_ledger','build_rolling_radar','build_etf_flows','build_sector_crossborder',
    'build_latest_industry','test_latest_industry','build_attribution','verify_rolling_latest',
    'build_disclosed_industry_history','build_industry_drilldown','test_disclosed_industry_history',
    'report_latest_strategy','test_project_review']

class Jobs:
    def __init__(self,review):self.review=review;self.thread=None;self.mutex=threading.Lock()
    def busy(self):return self.thread is not None and self.thread.is_alive()
    def start(self,key,data):
        with self.mutex:
            if self.busy():raise ValueError('已有更新任务，请等待完成')
            p=self.review.approve(key,data)
            self.thread=threading.Thread(target=self.run,args=(p,),daemon=False);self.thread.start()
            return p
    def run(self,p,executor=None):
        review=self.review;job={'id':p['id'],'status':'waiting_for_lock','proposal_id':p['id'],'steps':[],'started_at':now()}
        def status(**values):job.update(values);review.put('job',job)
        root=review.root;backend=root/'backend';backup=review.store/'runs'/p['id']
        original={};created=set();override=backend/'human-approved-mappings.json'
        lock=None
        try:
            sys.path.insert(0,str(backend))
            from update_lock import daily_writer_lock
            lock=daily_writer_lock(backend/'daily-update.lock');lock.__enter__()
            if True:
                if review.fingerprint(p['etf_code'])!=p['before_fingerprint']:raise ValueError('等待期间映射已变更，请重新核验')
                e=review.get('evidence',p['evidence_id'])
                from .core import sha
                if sha((root/e['path']).read_bytes())!=p['evidence_sha256']:raise ValueError('证据已变化')
                status(status='snapshot')
                # Generated artifacts are recoverable; all source evidence remains untouched.
                for folder,pattern in [(backend,'*.json'),(root/'data/generated','*.js'),(root/'reports','*.md'),(root/'reports','*.json'),(root/'reports','*.csv')]:
                    for file in folder.glob(pattern):
                        dest=backup/file.relative_to(root);dest.parent.mkdir(parents=True,exist_ok=True)
                        shutil.copy2(file,dest);original[file]=dest
                before=set(backend.glob('*.json'))|set((root/'data/generated').glob('*.js'))|set((root/'reports').glob('*'))
                save(backup/'manifest.json',{'original':[str(f.relative_to(root)) for f in original],
                    'before':[str(f.relative_to(root)) for f in before],'override_existed':override in original})
                rows=json.loads(override.read_text(encoding='utf8'))['records'] if override.exists() else []
                if any(r['etf_code']==p['etf_code'] and r['effective_from']>=p['effective_from'] for r in rows):
                    raise ValueError('已有同日或更晚的人工记录，请先复核有效区间')
                target=p['target'];name=next(n for n in target['names'] if any(n in e for e in p['excerpts']))
                save(override,{'records':rows+[{'etf_code':p['etf_code'],'target':target,'index_name':name,
                    'source':p['source'],'effective_from':p['effective_from'],'before':p['before'],
                    'proposal_id':p['id'],'reviewer':p['reviewer'],'approved_at':p['approved_at'],
                    'evidence_sha256':p['evidence_sha256']}]})
                status(status='rebuilding')
                log=backup/'rebuild.log'
                for script in SCRIPTS:
                    status(current_step=script)
                    if executor:executor(script)
                    else:
                        with log.open('a',encoding='utf8') as stream:
                            result=subprocess.run([sys.executable,str(backend/(script+'.py'))],cwd=root,stdout=stream,stderr=subprocess.STDOUT,timeout=1800)
                        if result.returncode:raise RuntimeError(script+' 执行失败，查看本地任务日志')
                    job['steps'].append(script);status()
                from .daily import generate
                generate(root)
                if executor is None:
                    from .attribution import generate as attribution
                    attribution(root)
                p.update(status='applied',applied_at=now());review.put('proposal',p)
                status(status='completed',finished_at=now(),current_step=None)
        except Exception as error:
            if original:
                for file,dest in original.items():shutil.copy2(dest,file)
                if override not in original and override.exists():override.unlink()
                if 'before' in locals():
                    after=set(backend.glob('*.json'))|set((root/'data/generated').glob('*.js'))|set((root/'reports').glob('*'))
                    for file in after-before:
                        if file.is_file():
                            target=backup/'failed-new'/file.relative_to(root);target.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(file),target)
            p.update(status='apply_failed',error=str(error));review.put('proposal',p)
            status(status='failed',error=str(error),rolled_back=bool(original),finished_at=now())
        finally:
            if lock is not None:
                try:lock.__exit__(None,None,None)
                except (RuntimeError,AttributeError):pass

    def recover(self):
        """Never resume an approval silently after a process restart."""
        for job in self.review.all('job'):
            if job['status'] in ('completed','failed','interrupted'):continue
            root=self.review.root;backup=self.review.store/'runs'/job['id'];manifest=backup/'manifest.json'
            sys.path.insert(0,str(root/'backend'))
            from update_lock import daily_writer_lock
            with daily_writer_lock(root/'backend/daily-update.lock'):
                if manifest.exists():
                    info=json.loads(manifest.read_text(encoding='utf8'))
                    for name in info['original']:shutil.copy2(backup/name,root/name)
                    override=root/'backend/human-approved-mappings.json'
                    if not info['override_existed'] and override.exists():override.unlink()
                    before={root/name for name in info['before']}
                    after=set((root/'backend').glob('*.json'))|set((root/'data/generated').glob('*.js'))|set((root/'reports').glob('*'))
                    for file in after-before:
                        if file.is_file():
                            target=backup/'interrupted-new'/file.relative_to(root);target.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(file),target)
                job.update(status='interrupted',error='上次服务中断，已恢复有备份的结果；请重新核验后提交',finished_at=now())
                self.review.put('job',job)
                p=self.review.get('proposal',job['proposal_id']);p.update(status='apply_failed',error=job['error']);self.review.put('proposal',p)
