"""Loopback API contracts. Only temporary fixtures are writable in this test."""
import threading,unittest,secrets,json,urllib.request,urllib.error
from .test_workflow import Workflow
from .server import Handler,ThreadingHTTPServer
from .jobs import Jobs

class HTTP(Workflow):
    def setUp(self):
        super().setUp();self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.server.review=self.review;self.server.jobs=Jobs(self.review);self.server.token=secrets.token_hex(20)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.base='http://127.0.0.1:'+str(self.server.server_port)
    def tearDown(self):self.server.shutdown();self.server.server_close();super().tearDown()
    def request(self,path,data=None,headers=None):
        raw=json.dumps(data).encode() if data is not None else None
        req=urllib.request.Request(self.base+path,data=raw,headers=headers or {})
        return urllib.request.urlopen(req,timeout=5)
    def test_api_audit(self):
        with self.request('/api/state') as r:data=json.load(r)
        self.assertEqual(data['audit']['counts']['mapping'],1);self.assertFalse(data['model']['enabled'])
    def test_no_token_no_write(self):
        with self.assertRaises(urllib.error.HTTPError) as err:self.request('/api/approve',{'id':'a'*32},{'Content-Type':'application/json'})
        self.assertEqual(err.exception.code,400);self.assertFalse((self.root/'backend/human-approved-mappings.json').exists())
    def test_cross_origin_blocked(self):
        with self.assertRaises(urllib.error.HTTPError):self.request('/api/session',headers={'Origin':'https://untrusted.example'})
    def test_backend_private(self):
        with self.assertRaises(urllib.error.HTTPError):self.request('/backend/human-approved-mappings.json')

if __name__=='__main__':unittest.main()
