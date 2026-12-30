"""Web server: dashboard + JSON API for call QA auditing."""
import json, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def run(handler, port=None):
    port=int(port or os.environ.get("PORT","8000"))
    print(f"Serving on http://localhost:{port}")
    ThreadingHTTPServer(("0.0.0.0",port),handler).serve_forever()
class Base(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def send_json(self,obj,code=200):
        b=json.dumps(obj,default=str).encode(); self.send_response(code)
        self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
    def body(self):
        n=int(self.headers.get("Content-Length") or 0)
        raw=self.rfile.read(n) if n else b"{}"
        return json.loads(raw or b"{}")
    def dashboard(self):
        p=ROOT/"dashboard.html"; b=p.read_bytes(); self.send_response(200)
        self.send_header("Content-Type","text/html; charset=utf-8"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)

from call_qa import audit, classify_text
class Handler(Base):
    def do_GET(self):
        if self.path in ("/","/dashboard.html"): return self.dashboard()
        if self.path=="/api/health": return self.send_json({"status":"ok","service":"multilingual-call-qa-auditor"})
        if self.path=="/api/sample":
            return self.send_json({"transcript":(ROOT/"samples/call.txt").read_text()})
        return self.send_json({"error":"not found"},404)
    def do_POST(self):
        try:
            data=self.body()
            if self.path=="/api/audit":
                text=data.get("transcript",data.get("text",""))
                if not str(text).strip(): raise ValueError("transcript is required")
                return self.send_json(audit(str(text)))
            if self.path=="/api/audit/batch":
                out=[]
                for item in data.get("transcripts",[]):
                    if isinstance(item,dict): name,text=item.get("name","call"),item.get("transcript",item.get("text",""))
                    else: name,text="call",item
                    out.append({"name":name,"result":audit(str(text))})
                return self.send_json({"results":out,"count":len(out)})
            if self.path=="/api/ml/classify":
                text=data.get("text",data.get("transcript",""))
                if not str(text).strip(): raise ValueError("text is required")
                return self.send_json(classify_text(str(text)))
            return self.send_json({"error":"not found"},404)
        except Exception as e: return self.send_json({"error":str(e)},400)
if __name__=="__main__": run(Handler)
