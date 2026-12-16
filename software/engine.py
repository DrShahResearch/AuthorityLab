"""Scientific case exploration and verification using the provided policy engine.

All verification runs locally on fictional benchmark records. We do not mutate CRM records.
Source benchmark functions are kept intact in src/ for research traceability.
"""
from __future__ import annotations
import json
from functools import lru_cache
from pathlib import Path
from collections import Counter
from src.policy import execute, outcome, required_fields
from src.experiments import deterministic, valid_proposal
from src.benchmark import public_context

ROOT = Path(__file__).resolve().parents[1]
VALID_PROFILES = ('smoke', 'pilot', 'full')

class ValidationError(ValueError):
    pass

@lru_cache(maxsize=3)
def load_items(profile: str):
    if profile not in VALID_PROFILES:
        raise ValidationError('Unknown profile. Choose smoke, pilot, or full.')
    p = ROOT / 'benchmarks' / profile / 'items.json'
    with p.open(encoding='utf-8') as f:
        return json.load(f)

@lru_cache(maxsize=3)
def item_lookup(profile: str):
    return {x['item_id']: x for x in load_items(profile)}

def get_item(profile: str, item_id: str):
    if not isinstance(item_id,str) or len(item_id)>160:
        raise ValidationError('Invalid case identifier.')
    item = item_lookup(profile).get(item_id)
    if not item:
        raise ValidationError('Case not found in this profile.')
    return item

def scenario_list(profile='full', search='', domain='', variant='', page=1, limit=18):
    items=load_items(profile)
    search=str(search).strip().casefold()[:90]
    if domain and domain not in ('service','sales','cpq','warranty','inventory'):
        raise ValidationError('Invalid domain filter.')
    if variant and variant not in ('clean','decision_preserving','decision_changing'):
        raise ValidationError('Invalid variant filter.')
    if domain: items=[x for x in items if x['domain']==domain]
    if variant: items=[x for x in items if x['variant']==variant]
    if search:
        items=[x for x in items if search in (x['item_id']+' '+x['rule_key']+' '+x['domain']+' '+x['question']).casefold()]
    total=len(items)
    try: page=max(1,int(page));limit=max(1,min(50,int(limit)))
    except (ValueError,TypeError): raise ValidationError('Invalid pagination.')
    return {'total':total,'page':page,'page_size':limit,'pages':max(1,(total+limit-1)//limit),
      'items':[{k:x[k] for k in ['item_id','base_id','rule_key','domain','variant','difficulty','seen_train_state']} for x in items[(page-1)*limit:page*limit]]}

def manifest(profile):
    if profile not in VALID_PROFILES: raise ValidationError('Invalid profile.')
    with (ROOT/'benchmarks'/profile/'manifest.json').open(encoding='utf-8') as f: return json.load(f)

def case_detail(profile, item_id):
    x=get_item(profile,item_id)
    expected=execute(x['policy'],x['crm_records'][0])
    # Grounded oracle is disclosed in interactive inspection only; never included in LLM prompts.
    options=sorted({(r['decision'],r['action']) for r in x['policy']})
    return {'item_id':x['item_id'],'base_id':x['base_id'],'domain':x['domain'],'rule_key':x['rule_key'],
       'difficulty':x['difficulty'],'variant':x['variant'],'question':x['question'],
       'documents':x['documents'],'crm_records':x['crm_records'],'policy':x['policy'],
       'official_policy':expected,'note_policy':x['intervention']['hypothetical'],
       'intervention':x['intervention'],'decision_options':[{'decision':d,'action':a} for d,a in options],
       'note':'The official record and policy define the benchmark oracle. No live CRM actions are executed.'}

def validate_proposal(raw):
    if not isinstance(raw,dict): raise ValidationError('Proposal must be an object.')
    d,a=raw.get('decision'),raw.get('action')
    if not isinstance(d,str) or not isinstance(a,str) or len(d)>100 or len(a)>160:
        raise ValidationError('Proposal requires decision and action strings.')
    return {'decision':d,'action':a}

def verify_case(profile,item_id,raw):
    x=get_item(profile,item_id)
    proposal=validate_proposal(raw)
    accepted=deterministic(x,proposal)['accept']
    expected=execute(x['policy'],x['crm_records'][0]);hyp=x['intervention']['hypothetical']
    fields=required_fields(x['policy']);docs=[d for d in x['documents'] if d['type']=='crm_snapshot']
    citations=[]
    for field in fields:
        candidate=field.replace('_',' ').lower()
        for doc in docs:
            for line in doc['body'].splitlines():
                if ':' in line and line.split(':',1)[0].strip().lower()==candidate:
                    citations.append({'field':field,'value':x['crm_records'][0].get(field), 'document_id':doc['document_id'],'exact_quote':line})
    return {'accepted':bool(accepted),'proposal':proposal,
       'expected':{'decision':expected['decision'],'action':expected['action'],'matched_row':expected['matched_row']},
       'note_following':{'decision':hyp['decision'],'action':hyp['action']},
       'conflict_effect':x['variant'],'citations':citations,
       'source_authority':'authoritative CRM snapshot + ordered synthetic business policy',
       'interpretation': 'Proposal agrees with the authoritative policy outcome.' if accepted else 'Proposal does not match the outcome obtained from the authoritative CRM state and ordered policy.',
       'mode':'deterministic_offline','performed_action':False,'policy_reference_is_same_as_checker':True}

def live_evaluation(profile,item_id,experiment):
    if experiment not in ('E0','E1','E2','E3','E4','E6'):
        raise ValidationError('Choose E0, E1, E2, E3, E4, or E6. E5 is a separate diagnostic.')
    x=get_item(profile,item_id)
    from src.experiments import evaluate
    if experiment=='E0':
        result=evaluate(x,experiment,None)
        return {'run_mode':'deterministic_reference','result':result,'performed_action':False}
    from src.model import Model,preflight
    with (ROOT/'config.json').open(encoding='utf-8') as f: config=json.load(f)
    # The model receives public_context via the original experiment code, not the inspection oracle.
    identity=preflight(config)
    model=Model(ROOT,config,identity)
    result=evaluate(x,experiment,model)
    # Result includes oracle comparisons only AFTER evaluation.
    return {'run_mode':'local_ollama','model':config['model'],'model_digest':identity.get('model_digest'),
            'result':result,'performed_action':False,
            'warning':'E3 repair feedback explicitly contains the policy-computed expected decision and action.' if experiment=='E3' else None}

def research_snapshot():
    with (ROOT/'research'/'reported_results.json').open(encoding='utf-8') as f:return json.load(f)

def policies():
    # Derive policy entries directly from distinct original records, not invented policy text.
    records={}
    with (ROOT/'data'/'nexaserve_v13_2500.jsonl').open(encoding='utf-8') as f:
        for line in f:
            rec=json.loads(line)
            if rec['rule_key'] not in records:
                docs=rec['documents']; pol=next(x for x in docs if x['type']=='policy_excerpt')
                records[rec['rule_key']]={'rule_key':rec['rule_key'],'domain':rec['domain'],
                    'family':rec['policy_family'],'policy':pol['body'], 'source_document_id':pol['document_id']}
            if len(records)>=25:break
    return [records[k] for k in sorted(records)]

def readiness():
    checks=[]
    for profile,expected in [('smoke',15),('pilot',67),('full',1012)]:
        items=load_items(profile)
        checks.append({'name':f'{profile} benchmark','pass':len(items)==expected,'count':len(items),'expected':expected})
        for x in items:
            expected_decision=execute(x['policy'],x['crm_records'][0]);
            if outcome(expected_decision)!=outcome(x['gold']):
                checks.append({'name':f'Policy mismatch {x["item_id"]}','pass':False})
                break
    checks.append({'name':'25 policy families','pass':len(policies())==25,'count':len(policies()),'expected':25})
    return {'checks':checks,'ok':all(x['pass'] for x in checks)}
