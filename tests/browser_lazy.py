"""Real CDP mobile/network test; no minimal-DOM substitution."""
import argparse,json,time,subprocess,requests,websocket,socket,os,shutil,base64
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
class Browser:
    def __init__(self,port,phone=False):
        out=ROOT/'browser-check';out.mkdir(exist_ok=True)
        executable=os.environ.get('CHROME_BIN') or shutil.which('google-chrome') or shutil.which('chromium') or r'C:\Program Files\Google\Chrome\Application\chrome.exe'
        self.process=subprocess.Popen([executable,'--headless','--no-sandbox','--disable-gpu','--no-first-run',
            '--remote-debugging-port='+str(port),'--user-data-dir='+str(out/('lazy-'+str(port))),'about:blank'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:pages=requests.get(f'http://127.0.0.1:{port}/json',timeout=.5).json();break
            except requests.RequestException:time.sleep(.1)
        self.ws=websocket.create_connection(pages[0]['webSocketDebuggerUrl'],suppress_origin=True,timeout=60)
        self.n=0;self.bytes=0;self.urls=[];self.events=[];self.failures=0;self.fail_limit=0
        self.call('Network.enable');self.call('Page.enable');self.call('Network.setCacheDisabled',{'cacheDisabled':True})
        if phone:
            self.call('Emulation.setDeviceMetricsOverride',{'width':390,'height':844,'deviceScaleFactor':3,'mobile':True})
            self.call('Network.emulateNetworkConditions',{'offline':False,'latency':150,'downloadThroughput':200000,'uploadThroughput':100000})
            self.call('Emulation.setCPUThrottlingRate',{'rate':4})
        else:self.call('Emulation.setDeviceMetricsOverride',{'width':1366,'height':1000,'deviceScaleFactor':1,'mobile':False})
    def call(self,name,params=None):
        self.n+=1;ident=self.n;self.ws.send(json.dumps({'id':ident,'method':name,'params':params or {}}))
        while True:
            r=json.loads(self.ws.recv())
            if r.get('method')=='Network.loadingFinished':self.bytes+=r['params'].get('encodedDataLength',0)
            if r.get('method')=='Network.requestWillBeSent':self.urls.append(r['params']['request']['url'])
            if r.get('method')=='Fetch.requestPaused':
                self.n+=1;self.failures+=1
                method='Fetch.fulfillRequest' if self.failures<=self.fail_limit else 'Fetch.continueRequest'
                params={'requestId':r['params']['requestId']}
                if method=='Fetch.fulfillRequest':params.update(responseCode=503,body=base64.b64encode(b'temporary failure').decode())
                self.ws.send(json.dumps({'id':self.n,'method':method,'params':params}))
            if r.get('id')==ident:
                if 'error' in r:raise RuntimeError(r['error'])
                return r.get('result',{})
    def js(self,code):
        r=self.call('Runtime.evaluate',{'expression':code,'returnByValue':True,'awaitPromise':True})
        if 'exceptionDetails' in r:raise RuntimeError(r['exceptionDetails'])
        return r['result'].get('value')
    def wait(self,condition,seconds=45):
        end=time.time()+seconds
        while time.time()<end:
            if self.js(condition):return
            time.sleep(.15)
        raise RuntimeError('Timed out: '+condition+' / '+str(self.js("document.getElementById('load-state')?.textContent")))
    def close(self):self.ws.close();self.process.terminate();self.process.wait(timeout=10)

def check(url,phone,port):
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    b=Browser(port,phone);started=time.time()
    try:
        b.call('Page.navigate',{'url':url})
        b.wait("document.querySelectorAll('#disclosed-rows tr').length===31 && document.getElementById('load-state').hidden")
        first={'ready_ms':round((time.time()-started)*1000),'transfer_bytes':b.bytes,'requests':len(b.urls),
            'fcp_ms':b.js("performance.getEntriesByName('first-contentful-paint')[0]?.startTime"),
            'urls':list(b.urls)}
        assert first['transfer_bytes']<2*1024*1024,first
        assert not any('/dates/' in u and any(n in u for n in ('ETF','DRILLDOWN','ROLLING_RADAR')) for u in first['urls']),first
        results={'first_screen':True,'initial_under_2mb':True}
        results['no_page_horizontal_overflow']=b.js('document.documentElement.scrollWidth<=innerWidth+1')
        shot=b.call('Page.captureScreenshot',{'format':'png','captureBeyondViewport':False})
        (ROOT/'browser-check'/('mobile-lazy.png' if phone else 'desktop-lazy.png')).write_bytes(base64.b64decode(shot['data']))
        assert results['no_page_horizontal_overflow'],b.js("JSON.stringify({width:innerWidth,scroll:document.documentElement.scrollWidth,offenders:[...document.querySelectorAll('body *')].filter(e=>e.getBoundingClientRect().right>innerWidth+2).slice(0,8).map(e=>({id:e.id,tag:e.tagName,right:e.getBoundingClientRect().right}))})")
        b.fail_limit=1
        b.call('Fetch.enable',{'patterns':[{'urlPattern':'*ROLLING_RADAR.json*','requestStage':'Request'}]})
        b.js("document.querySelector('[data-main-view=\"index\"]').click()")
        b.wait("document.querySelectorAll('#rows tr[data-code]').length>0 && document.getElementById('load-state').hidden")
        results['index']=True;results['index_paged']=b.js("document.querySelectorAll('#rows tr').length<=50")
        results['retry_after_503']=b.failures==2
        assert results['retry_after_503'];b.call('Fetch.disable')
        b.js("document.querySelector('[data-main-view=\"etf\"]').click()")
        b.wait("document.querySelectorAll('#etf-rows tr[data-etf-code]').length>0 && document.getElementById('load-state').hidden")
        results['ETF']=True;results['ETF_paged']=b.js("document.querySelectorAll('#etf-rows tr').length<=50")
        b.js("document.querySelector('[data-main-view=\"industry\"]').click();document.getElementById('date').value='0';document.getElementById('date').dispatchEvent(new Event('change'))")
        b.wait("document.getElementById('disclosed-coverage').textContent.includes('历史披露持仓估算') && document.getElementById('load-state').hidden")
        results['historical_industry']=True
        b.js("document.querySelector('[data-sector-pick]').click();document.getElementById('drill-selected-indices').click()")
        b.wait("document.querySelectorAll('[data-drill-index]').length>0 && document.getElementById('load-state').hidden")
        results['drill_index']=True
        b.js("document.querySelector('[data-drill-index]').click()")
        b.wait("document.querySelectorAll('[data-drill-fund]').length>0 && document.getElementById('load-state').hidden")
        results['drill_ETF']=True
        b.js("document.getElementById('mapping-section').scrollIntoView()")
        b.wait("document.querySelectorAll('#mapping-rows tr').length>1")
        results['mapping_paged']=b.js("document.querySelectorAll('#mapping-rows tr').length<=50")
        b.js("document.getElementById('mapping-search').value='510300';document.getElementById('mapping-search').dispatchEvent(new Event('input'))")
        b.wait("document.querySelector('#mapping-rows')?.textContent.includes('510300')")
        results['mapping_search']=True
        b.failures=0;b.fail_limit=10
        b.call('Fetch.enable',{'patterns':[{'urlPattern':'*/dates/*','requestStage':'Request'}]})
        b.js("document.querySelector('[data-main-view=\"industry\"]').click();document.getElementById('date').value='1';document.getElementById('date').dispatchEvent(new Event('change'))")
        b.wait("document.getElementById('load-state').textContent.includes('加载失败')")
        results['failed_load_visible']=True
        results['old_data_retained']=b.js("document.querySelectorAll('#disclosed-rows tr').length===31")
        b.call('Fetch.disable')
        b.js("document.querySelector('#load-state button').click()")
        b.wait("document.querySelectorAll('#disclosed-rows tr').length===31 && document.getElementById('load-state').hidden")
        results['manual_retry_recovers']=True
        # Actual browser download, outside the measured initial-load budget.
        downloads=ROOT/'browser-check'/('downloads-'+str(port));downloads.mkdir(exist_ok=True)
        b.call('Browser.setDownloadBehavior',{'behavior':'allow','downloadPath':str(downloads)})
        b.js("document.querySelector('a[download][href$=\".csv\"]').click()")
        end=time.time()+30;files=[]
        while time.time()<end:
            files=list(downloads.glob('*.csv'))
            if files:break
            time.sleep(.1)
        assert files,'CSV download did not finish'
        payload=files[0].read_text(encoding='utf-8-sig')
        assert len(payload)>10 and '\ufffd' not in payload,'Invalid CSV encoding'
        results['csv_browser_download']=True
        return {'url':url,'mobile':phone,'network':'1.6Mbps / 150ms latency, CPU 4x' if phone else 'unthrottled','first':first,'checks':results}
    finally:b.close()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--url',default='http://127.0.0.1:8766/lazy-check.html');p.add_argument('--phone',action='store_true');args=p.parse_args()
    result=check(args.url,args.phone,9235 if args.phone else 9234)
    (ROOT/'browser-check'/('mobile-performance.json' if args.phone else 'desktop-performance.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result,ensure_ascii=False))
