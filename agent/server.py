"""Loopback review service. Run python -m agent.server from project root."""
import argparse,json,mimetypes,secrets
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit,unquote
from .core import Review
from .jobs import Jobs
from .model_gateway import status
from .daily import generate

ROOT=Path(__file__).resolve().parent.parent
class Handler(BaseHTTPRequestHandler):
    def send(self,value,code=200):
        raw=json.dumps(value,ensure_ascii=False).encode();self.send_response(code)
        self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(raw)))
        self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(raw)
    def guard(self):
        host=self.headers.get('Host','')
        if host not in (f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'):raise ValueError('只允许本机访问')
        origin=self.headers.get('Origin')
        if origin and origin not in (f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'):raise ValueError('请求来源不符')
    def do_GET(self):
        try:
            self.guard();path=urlsplit(self.path).path
            if path=='/api/session':return self.send({'token':self.server.token,'model':status(),'busy':self.server.jobs.busy()})
            if path=='/api/state':
                r=self.server.review
                return self.send({'audit':r.audit(),'proposals':r.all('proposal'),'jobs':r.all('job'),
                    'funds':[{'code':v['etf_code'],'name':v['name']} for v in r.ledger()],
                    'catalog':r.catalog(),'model':status(),'busy':self.server.jobs.busy()})
            if path=='/api/daily':return self.send(generate(self.server.review.root))
            if path=='/api/attribution':
                from .attribution import generate as facts
                r=self.server.review
                if self.server.jobs.busy():raise ValueError('映射重算中，请待完成后查看归因')
                drafts=[{k:v for k,v in d.items() if k!='facts'} for d in r.all('attribution')[:10]]
                return self.send({'facts':facts(r.root),'news':r.all('news'),'drafts':drafts,'model':status()})
            if path.startswith('/api/evidence/'):
                e=self.server.review.get('evidence',path.rsplit('/',1)[-1]);return self.send({'name':e['name'],'text':e['text'],
                    'source_url':e['source_url'],'sha256':e['sha256'],'status':e['source_status']})
            # Static data is readable while evidence/credentials and workflow database are private.
            rel=unquote(path).lstrip('/') or 'agent/ui/index.html'
            file=(ROOT/rel).resolve()
            if ROOT not in file.parents or not file.is_file():raise ValueError('文件不存在')
            allowed=rel in ('real-radar.html','real-radar.js','real-radar.css','index.html','backend/agent-attribution-facts.json','backend/latest-industry-estimate.json') or rel.startswith(('agent/ui/','data/generated/','reports/','docs/'))
            if not allowed:raise ValueError('该路径不公开')
            raw=file.read_bytes();self.send_response(200)
            self.send_header('Content-Type',mimetypes.guess_type(file.name)[0] or 'application/octet-stream')
            self.send_header('X-Content-Type-Options','nosniff');self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
        except (ValueError,KeyError,FileNotFoundError) as e:self.send({'error':str(e)},400)
        except Exception:self.send({'error':'请求失败，请查看本地服务终端'},500)
    def do_POST(self):
        try:
            self.guard()
            if not secrets.compare_digest(self.headers.get('X-Review-Token',''),self.server.token):raise ValueError('页面会话失效，请刷新')
            if self.headers.get('Content-Type','').split(';')[0]!='application/json':raise ValueError('仅支持JSON请求')
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=12*1024*1024:raise ValueError('请求过大或为空')
            data=json.loads(self.rfile.read(size));path=urlsplit(self.path).path;r=self.server.review
            if path=='/api/upload':result=r.upload(data)
            elif path=='/api/proposals':result=r.propose(data)
            elif path=='/api/approve':result=self.server.jobs.start(data['id'],data)
            elif path=='/api/reject':result=r.reject(data['id'])
            elif path.startswith('/api/attribution/'):
                if self.server.jobs.busy():raise ValueError('映射重算中，请等待完成')
                from . import news,editor
                if path=='/api/attribution/news':result=news.ingest(r,data)
                elif path=='/api/attribution/review-news':result=news.confirm(r,data)
                elif path=='/api/attribution/draft':result=editor.draft(r,data.get('use_model') is True)
                elif path=='/api/attribution/publish':result=editor.publish(r,data)
                else:raise ValueError('归因接口不存在')
            else:raise ValueError('接口不存在')
            self.send(result)
        except (ValueError,KeyError,StopIteration) as e:self.send({'error':str(e)},400)
        except Exception:self.send({'error':'处理失败，请核对文件格式或查看本地终端'},500)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8765);args=parser.parse_args()
    app=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    app.token=secrets.token_urlsafe(32);app.review=Review(ROOT);app.jobs=Jobs(app.review)
    app.jobs.recover()
    print(f'审核工作台 http://127.0.0.1:{args.port}/ ，模型调用未启用。',flush=True)
    try:app.serve_forever()
    except KeyboardInterrupt:pass
    finally:app.server_close()
if __name__=='__main__':main()
