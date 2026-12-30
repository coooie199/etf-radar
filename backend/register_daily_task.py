"""Register tomorrow's 07:00 interactive, least-privilege Windows task via XML."""
import csv,json,os,re,subprocess,sys
import xml.etree.ElementTree as ET
from datetime import datetime,timedelta,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parent
NAME='ETF-Capital-Flow-Radar-Daily'
NS='http://schemas.microsoft.com/windows/2004/02/mit/task'
def build_xml(sid,pythonw,runner,start):
    ET.register_namespace('',NS)
    def child(parent,tag,text=None,**attrs):
        el=ET.SubElement(parent,'{'+NS+'}'+tag,attrs)
        if text is not None:el.text=text
        return el
    root=ET.Element('{'+NS+'}Task',version='1.2')
    info=child(root,'RegistrationInfo');child(info,'Description','ETF daily disclosures, dated events, local calculations and Markdown audits; logged-in user and network required.')
    triggers=child(root,'Triggers');trigger=child(triggers,'CalendarTrigger')
    child(trigger,'StartBoundary',start);child(trigger,'Enabled','true');child(child(trigger,'ScheduleByDay'),'DaysInterval','1')
    principal=child(child(root,'Principals'),'Principal',id='Author');child(principal,'UserId',sid);child(principal,'LogonType','InteractiveToken');child(principal,'RunLevel','LeastPrivilege')
    settings=child(root,'Settings')
    for tag,value in [('MultipleInstancesPolicy','IgnoreNew'),('DisallowStartIfOnBatteries','false'),('StopIfGoingOnBatteries','false'),('StartWhenAvailable','true'),('Enabled','true'),('ExecutionTimeLimit','PT2H')]:child(settings,tag,value)
    restart=child(settings,'RestartOnFailure');child(restart,'Interval','PT10M');child(restart,'Count','2')
    action=child(child(root,'Actions',Context='Author'),'Exec');child(action,'Command',str(pythonw));child(action,'Arguments','"'+str(runner)+'"');child(action,'WorkingDirectory',str(ROOT.parent))
    return ET.tostring(root,encoding='utf-16',xml_declaration=True)
def main():
    if os.name!='nt':raise RuntimeError('Windows-only task registration')
    if '--unregister' in sys.argv:
        status_path=ROOT/'scheduled-task-status.json'
        prior=json.loads(status_path.read_text(encoding='utf8'))
        if prior.get('task_name')!=NAME or not prior.get('registered'):raise ValueError('No owned registered task recorded')
        query=subprocess.run(['schtasks.exe','/Query','/TN',NAME,'/XML'],capture_output=True,check=True)
        xml=None
        for encoding in ('utf-16','utf-8-sig','gbk'):
            try:
                text=query.stdout.decode(encoding)
                if not text.lstrip('\ufeff \r\n').startswith('<'):continue
                xml=ET.fromstring(re.sub(r'<\?xml[^>]*\?>','',text,count=1));break
            except (UnicodeError,ET.ParseError):continue
        if xml is None:raise ValueError('Could not verify task XML; no deletion performed')
        arguments=xml.find('.//{'+NS+'}Arguments')
        if arguments is None or str(ROOT/'run_scheduled_update.py') not in arguments.text:raise ValueError('Task action differs; no deletion performed')
        result=subprocess.run(['schtasks.exe','/Delete','/TN',NAME,'/F'],capture_output=True,check=True)
        prior.update(registered=False,removed_at=datetime.now().astimezone().isoformat(),reason='User prefers future cloud scheduling; local recurring task removed')
        status_path.write_text(json.dumps(prior,ensure_ascii=False,indent=2),encoding='utf8')
        print(json.dumps({'task_name':NAME,'registered':False,'removed':True}));return
    state={'task_name':NAME,'registered':False,'schedule':'07:00 Asia/Shanghai','needs_logged_in_user':True,'checked_at':datetime.now().astimezone().isoformat()}
    try:
        if datetime.now().astimezone().utcoffset()!=timedelta(hours=8):raise ValueError('Windows timezone must be UTC+08:00')
        pythonw=Path(sys.executable).with_name('pythonw.exe');runner=ROOT/'run_scheduled_update.py'
        if not pythonw.is_file():raise ValueError('Windowless Python executable unavailable')
        who=subprocess.run(['whoami','/user','/fo','csv','/nh'],capture_output=True,check=True)
        match=re.search(r'S-1-[0-9-]+',who.stdout.decode(errors='replace'))
        if not match:raise ValueError('Could not identify current-user SID')
        existing=subprocess.run(['schtasks.exe','/Query','/TN',NAME,'/XML'],capture_output=True)
        if existing.returncode==0 and str(runner).encode('utf-16-le') not in existing.stdout and str(runner).encode() not in existing.stdout:
            raise ValueError('An unrelated task already uses this name; no overwrite')
        start=(datetime.now(timezone(timedelta(hours=8))).date()+timedelta(days=1)).isoformat()+'T07:00:00+08:00'
        path=ROOT/'daily-task-definition.xml';path.write_bytes(build_xml(match[0],pythonw,runner,start))
        result=subprocess.run(['schtasks.exe','/Create','/TN',NAME,'/XML',str(path),'/F'],capture_output=True)
        state['registration_output']=(result.stdout+result.stderr).decode('gbk',errors='replace')
        if result.returncode:raise RuntimeError(state['registration_output'])
        check=subprocess.run(['schtasks.exe','/Query','/TN',NAME,'/XML'],capture_output=True,check=True)
        state.update(registered=True,start_boundary=start,principal_sid=match[0],task_xml=str(path),registration_verified=bool(check.stdout))
    except Exception as error:state['error']=str(error);raise
    finally:
        (ROOT/'scheduled-task-status.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8')
        print(json.dumps(state,ensure_ascii=False))
if __name__=='__main__':main()
