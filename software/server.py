"""Local-only HTTP server and JSON API for AuthorityLab.
No third-party web dependency, cloud connection, telemetry, or CRM mutation.
"""
from __future__ import annotations
import csv,io,json,mimetypes,urllib.parse
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from software import engine

WEB=Path(__file__).resolve().parents[1]/'website'
MAX_REQUEST=16384

class AppHandler(BaseHTTPRequestHandler):
    server_version='AuthorityLab/1.0'
    def log_message(self,format,*args):
        print('%s - %s'%(self.address_string(),format%args))
    def headers_common(self, content_type, length):
        self.send_response(200)
        self.send_header('Content-Type',content_type)
        self.send_header('Content-Length',str(length))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'")
        self.end_headers()
    def send_bytes(self,data,content_type):
        self.headers_common(content_type,len(data));self.wfile.write(data)
    def send_json(self,payload):
        self.send_bytes(json.dumps(payload,ensure_ascii=False,allow_nan=False).encode('utf-8'),'application/json; charset=utf-8')
    def error(self,code,message):
        data=json.dumps({'error':message}).encode();self.send_response(code);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def do_GET(self):
        route=urllib.parse.urlsplit(self.path)
        path=urllib.parse.unquote(route.path)
        q={k:v[-1] for k,v in urllib.parse.parse_qs(route.query).items()}
        try:
            if path=='/api/health': return self.send_json({'ok':True,'name':'AuthorityLab','version':'1.0.0','profiles':['smoke','pilot','full'],'no_live_actions':True})
            if path=='/api/overview':
                return self.send_json({'reported':engine.research_snapshot(),'manifests':{p:{k:engine.manifest(p)[k] for k in ['profile','base_count','variant_count','variant_counts','difficulty_counts']} for p in engine.VALID_PROFILES}})
            if path=='/api/cases':return self.send_json(engine.scenario_list(**{k:v for k,v in q.items() if k in ('profile','search','domain','variant','page','limit')}))
            if path=='/api/case':return self.send_json(engine.case_detail(q.get('profile','full'),q.get('id','')))
            if path=='/api/policies':return self.send_json({'policies':engine.policies()})
            if path=='/api/ready':return self.send_json(engine.readiness())
            if path=='/api/ollama':
                from src.model import preflight
                try:
                    cfg=json.loads((engine.ROOT/'config.json').read_text(encoding='utf-8'))
                    from urllib.request import urlopen
                    from urllib.error import URLError
                    # Limit preflight time for the check; never perform remote calls by default.
                    info=preflight({**cfg,'ollama_url':cfg['ollama_url']})
                    return self.send_json({'connected':True,'model':cfg['model'],'version':info['ollama_version']})
                except Exception as exc:return self.send_json({'connected':False,'reason':str(exc)[:240]})
            if path=='/api/export':
                profile=q.get('profile','full')
                rows=engine.load_items(profile)
                s=io.StringIO();w=csv.writer(s)
                w.writerow(['item_id','base_id','domain','rule_key','variant','difficulty','official_decision','official_action'])
                for x in rows:
                    truth=engine.execute(x['policy'],x['crm_records'][0]);w.writerow([x['item_id'],x['base_id'],x['domain'],x['rule_key'],x['variant'],x['difficulty'],truth['decision'],truth['action']])
                return self.send_bytes(s.getvalue().encode('utf-8'),'text/csv; charset=utf-8')
            if path in ('/','/index.html'):path='/index.html'
            # Strict path allowlist; no arbitrary filesystem access.
            if path not in ('/index.html','/styles.css','/app.js'):return self.error(404,'Not found')
            file=WEB/path.lstrip('/');return self.send_bytes(file.read_bytes(),mimetypes.guess_type(file.name)[0] or 'application/octet-stream')
        except (ValueError,engine.ValidationError) as exc:self.error(400,str(exc))
        except Exception as exc:self.error(500,'Server error: '+str(exc)[:160])
    def do_POST(self):
        route=urllib.parse.urlsplit(self.path)
        if route.path not in ('/api/verify','/api/run'):return self.error(404,'Not found')
        try:
            n=int(self.headers.get('Content-Length','0'))
            if n<2 or n>MAX_REQUEST:return self.error(413,'Invalid request size.')
            payload=json.loads(self.rfile.read(n))
            if not isinstance(payload,dict):return self.error(400,'Expected JSON object.')
            profile=payload.get('profile','full');id=payload.get('item_id','')
            if route.path=='/api/verify':return self.send_json(engine.verify_case(profile,id,payload.get('proposal')))
            return self.send_json(engine.live_evaluation(profile,id,payload.get('experiment','E0')))
        except (ValueError,engine.ValidationError) as exc:self.error(400,str(exc))
        except Exception as exc:self.error(503,'Local model could not complete the request: '+str(exc)[:240])


def serve(host='127.0.0.1',port=8765):
    httpd=ThreadingHTTPServer((host,port),AppHandler)
    print(f'AuthorityLab running locally at http://{host}:{port} (Ctrl+C to stop)')
    try:httpd.serve_forever()
    except KeyboardInterrupt:print('\nStopping AuthorityLab.')
    finally:httpd.server_close()
