"""Loopback-only raw file streaming. Diagnostic input is never persisted."""
import io
import json
import threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from .analysis import analyze_stream
from .threads import MAX_TEXT
from .demo import THREADS,HISTOGRAM

STATIC=Path(__file__).with_name("static")
MAX_BROWSER_HEAP=2*1024**3
CSP="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'; connect-src 'self'"


class LocalServer(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,address):
        if address[0]!="127.0.0.1":raise ValueError("Local analyzer must bind to loopback.")
        self.analysis_lock=threading.Lock()
        super().__init__(address,Handler)


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def setup(self):
        super().setup();self.connection.settimeout(60)
    def send(self,status,content,mime="application/json; charset=utf-8"):
        if isinstance(content,str):content=content.encode()
        self.send_response(status);self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(content)));self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy",CSP);self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY");self.send_header("Referrer-Policy","no-referrer")
        self.end_headers()
        try:self.wfile.write(content)
        except (BrokenPipeError,ConnectionResetError,TimeoutError):pass
    def js(self,status,data):self.send(status,json.dumps(data,ensure_ascii=False))
    def error(self,status,text):self.js(status,{"error":text})
    def allow(self,post=False):
        host=self.headers.get("Host","")
        allowed={f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}"}
        if host not in allowed:self.error(403,"Loopback Host required.");return False
        origin=self.headers.get("Origin")
        if origin and origin!="http://"+host:self.error(403,"Cross-origin requests are not permitted.");return False
        if post and (self.headers.get("X-Java-Diagnostics")!="1" or self.headers.get_content_type()!="application/octet-stream"):
            self.error(415,"Raw diagnostic file and analyzer header required.");return False
        return True
    def do_GET(self):
        if not self.allow():return
        p=urlsplit(self.path).path
        static={"/":("index.html","text/html; charset=utf-8"),"/app.js":("app.js","text/javascript; charset=utf-8"),"/style.css":("style.css","text/css; charset=utf-8")}
        if p in static:
            file,mime=static[p]
            try:self.send(200,(STATIC/file).read_bytes(),mime)
            except OSError:self.error(500,"Unable to read local asset.")
        elif p in ("/api/demo/threads","/api/demo/histogram"):
            kind=p.rsplit("/",1)[-1];data=(THREADS if kind=="threads" else HISTOGRAM).encode()
            result=analyze_stream(kind,io.BytesIO(data),len(data));result["synthetic"]=True
            self.js(200,result)
        else:self.error(404,"Not found.")
    def do_POST(self):
        if not self.allow(True):return
        if self.path not in ("/api/analyze/threads","/api/analyze/histogram","/api/analyze/hprof"):
            return self.error(404,"Not found.")
        kind=self.path.rsplit("/",1)[-1]
        try:
            if self.headers.get("Transfer-Encoding"):raise ValueError()
            length=int(self.headers.get("Content-Length","-1"))
        except ValueError:return self.error(400,"Content-Length is required; chunked input is unsupported.")
        limit=MAX_BROWSER_HEAP if kind=="hprof" else MAX_TEXT
        if not 0<length<=limit:return self.error(413,f"File must be 1 byte to {limit//1024**2} MiB.")
        if not self.server.analysis_lock.acquire(blocking=False):return self.error(409,"Another analysis is running. Please wait.")
        try:
            result=analyze_stream(kind,self.rfile,length);result["synthetic"]=False
            self.js(200,result)
        except ValueError as exc:self.error(422,str(exc))
        except (OSError,TimeoutError):self.error(400,"Unable to read the complete file.")
        finally:self.server.analysis_lock.release()


def serve(port):
    with LocalServer(("127.0.0.1",port)) as server:
        print(f"Java Diagnostics Analyzer: http://127.0.0.1:{port}",flush=True)
        print("Input files are streamed locally; no cloud upload or persisted copy. Ctrl+C to exit.",flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:print("\nStopped.")
