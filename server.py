"""Local-only web UI. No access log containing user addresses."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from address import connect, lookup

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def respond(self,status,content,typ):
        self.send_response(status)
        self.send_header("Content-Type",typ)
        self.send_header("Content-Length",str(len(content)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.end_headers(); self.wfile.write(content)
    def do_GET(self):
        if self.path!="/":
            return self.respond(404,b"Not found","text/plain")
        self.respond(200,Path(__file__).with_name("index.html").read_bytes(),"text/html; charset=utf-8")
    def do_POST(self):
        if self.path!="/api/lookup":
            return self.respond(404,b"Not found","text/plain")
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=4096: raise ValueError()
            raw=json.loads(self.rfile.read(n))["address"]
            if not isinstance(raw,str) or len(raw)>200: raise ValueError()
        except (ValueError,TypeError,KeyError):
            return self.respond(400,b'{"status":"invalid"}',"application/json")
        conn=connect(self.server.db)
        try:
            result=lookup(conn,raw)
            self.respond(200,json.dumps(result,ensure_ascii=False).encode(),"application/json; charset=utf-8")
        finally:
            if conn is not None: conn.close()

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--db",default="data/address.sqlite")
    p.add_argument("--port",type=int,default=8000)
    a=p.parse_args()
    server=ThreadingHTTPServer(("127.0.0.1",a.port),Handler); server.db=a.db
    print("http://127.0.0.1:"+str(a.port))
    server.serve_forever()
