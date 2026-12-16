"""Local Ollama JSON calls, atomic caching, bounded retries and raw traces."""
import json,time,urllib.request,urllib.error
from pathlib import Path
from .benchmark import stable_hash,write_json

def request(url,data=None,timeout=10):
    req=urllib.request.Request(url,data=None if data is None else json.dumps(data).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=timeout) as response:return json.load(response)

def preflight(config):
    tags=request(config['ollama_url'].rstrip('/')+'/api/tags')['models']
    match=next((m for m in tags if m['name']==config['model']),None)
    if not match:raise RuntimeError('Model not installed. Available: '+', '.join(m['name'] for m in tags)+'. Edit config.json to an installed model; no automatic downloads.')
    return {'model_digest':match.get('digest','unknown'),'model_details':match.get('details',{}),
            'model_size_bytes':match.get('size'),'ollama_version':request(config['ollama_url'].rstrip('/')+'/api/version').get('version','unknown')}

class Model:
    def __init__(self,root,config,identity):
        self.root=Path(root);self.config=config;self.identity=identity
        self.directory=self.root/'cache';self.directory.mkdir(exist_ok=True)
    def call(self,stage,system,payload):
        cfg=self.config
        limit=cfg.get('extraction_tokens',cfg['max_output_tokens']) if stage.startswith('authority-extract') else cfg.get('short_output_tokens',cfg['max_output_tokens'])
        body={'model':cfg['model'],'stream':False,'format':'json','keep_alive':'30m',
              'messages':[{'role':'system','content':system},{'role':'user','content':json.dumps(payload,ensure_ascii=False)}],
              'options':{'temperature':0,'seed':cfg['seed'],'num_predict':limit,'num_ctx':cfg['context_tokens']}}
        if cfg.get('think') is not None:body['think']=cfg['think']
        key=stable_hash({'stage':stage,'request':body,'identity':self.identity})
        path=self.directory/(key+'.json')
        if path.exists():
            trace=json.loads(path.read_text(encoding='utf-8'));trace['cache_hit']=True;return trace
        attempts=[]
        for attempt in range(cfg['retries']+1):
            start=time.perf_counter();raw=None
            try:
                raw=request(cfg['ollama_url'].rstrip('/')+'/api/chat',body,cfg['timeout_seconds'])
                text=raw['message']['content'];parsed=json.loads(text)
                if not isinstance(parsed,dict):raise ValueError('Output is not a JSON object')
                # An output token cap is an error even if a truncated object happens to parse.
                if raw.get('done_reason')=='length':raise ValueError('Output token limit reached; increase max_output_tokens')
                attempts.append({'seconds':time.perf_counter()-start,'raw':raw,'error':None})
                trace={'call_id':key,'stage':stage,'parsed':parsed,'attempts':attempts,'cache_hit':False,
                    'seconds':sum(a['seconds'] for a in attempts),
                    'input_tokens':sum((a['raw'] or {}).get('prompt_eval_count',0) for a in attempts),
                    'output_tokens':sum((a['raw'] or {}).get('eval_count',0) for a in attempts),
                    'token_usage_complete':all(a['raw'] is not None for a in attempts)}
                write_json(path,trace);return trace
            except (urllib.error.URLError,TimeoutError,ValueError,KeyError) as exc:
                attempts.append({'seconds':time.perf_counter()-start,'raw':raw,'error':str(exc)})
        write_json(self.root/'errors'/(key+'.json'),{'stage':stage,'request':body,'attempts':attempts})
        raise RuntimeError(f'{stage} failed; trace saved. '+attempts[-1]['error'])
