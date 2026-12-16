"""Build paired evidence interventions without modifying authoritative facts."""
import copy, csv, hashlib, json, random
from collections import Counter, defaultdict
from pathlib import Path
from .policy import parse_policy, policy_text, required_fields, execute, outcome, complexity

VERSION='authority-benchmark-1.0'

def stable_hash(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def write_json(path,obj):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8');tmp.replace(path)

def load_records(root):
    return [json.loads(s) for s in (Path(root)/'data/nexaserve_v13_2500.jsonl').read_text(encoding='utf-8').splitlines() if s.strip()]

def state_key(r):
    return stable_hash([r['rule_key'],{k:v for k,v in r['crm_records'][0].items() if k not in ('case_id','object')}])

def select(records,profile,seed=20261020):
    split='test' if profile=='full' else 'validation'
    pool=[r for r in records if r['split']==split];rng=random.Random(seed)
    if profile=='full': return sorted(pool,key=lambda r:r['scenario_id'])
    key='domain' if profile=='smoke' else 'rule_key'
    groups=defaultdict(list)
    for r in pool:groups[r[key]].append(r)
    selected=[]
    for k in sorted(groups):
        g=sorted(groups[k],key=lambda r:r['scenario_id']);rng.shuffle(g);selected.append(g[0])
    return selected

def audit(records):
    failures=[];seen=set();splits=defaultdict(set)
    for r in records:
        if r['scenario_id'] in seen: failures.append([r['scenario_id'],'duplicate ID'])
        seen.add(r['scenario_id']);splits[state_key(r)].add(r['split'])
        actual=execute(parse_policy(policy_text(r)),r['crm_records'][0])
        if any(actual[k]!=r['gold'][k] for k in actual):failures.append([r['scenario_id'],'policy versus gold mismatch'])
    if failures: raise ValueError(str(failures[:10]))
    return {'records':len(records),'domain_counts':dict(Counter(r['domain'] for r in records)),
        'rule_counts':dict(Counter(r['rule_key'] for r in records)),
        'split_counts':dict(Counter(r['split'] for r in records)),
        'gold_mismatches':0,'unique_business_states':len(splits),
        'states_crossing_splits':sum(len(v)>1 for v in splits.values()),
        'test_records_with_train_state':sum(r['split']=='test' and 'train' in splits[state_key(r)] for r in records)}

def build(root,profile='pilot',seed=20261020):
    root=Path(root);records=load_records(root);report=audit(records)
    # Candidate vocabulary is derived ONLY from train, never from held-out outcomes.
    values=defaultdict(set)
    for r in records:
        if r['split']=='train':
            for f in required_fields(parse_policy(policy_text(r))):values[(r['rule_key'],f)].add(r['crm_records'][0][f])
    train_states={state_key(r) for r in records if r['split']=='train'}
    items=[];coverage=[]
    for r in select(records,profile,seed):
        rows=parse_policy(policy_text(r));state=r['crm_records'][0];truth=execute(rows,state)
        options=[]
        for field in required_fields(rows):
            preserving=[];changing=[]
            for v in sorted(values[(r['rule_key'],field)],key=str):
                if type(v)!=type(state[field]) or v==state[field]:continue
                hypothetical=execute(rows,dict(state,**{field:v}))
                (preserving if outcome(hypothetical)==outcome(truth) else changing).append(v)
            options.append((field,preserving,changing))
        # Prefer complete matched triples, then a changing pair, then a preserving pair.
        options.sort(key=lambda z:(-bool(z[1] and z[2]),-bool(z[2]),-bool(z[1]),z[0]))
        field,preserve,change=options[0]
        variants=[('clean',state[field])]
        if preserve:variants.append(('decision_preserving',preserve[0]))
        if change:variants.append(('decision_changing',change[0]))
        coverage.append({'scenario_id':r['scenario_id'],'rule_key':r['rule_key'],'field':field,
            'preserving_available':bool(preserve),'changing_available':bool(change),'complete_triple':bool(preserve and change)})
        for kind,value in variants:
            docs=copy.deepcopy(r['documents']);note=next(d for d in docs if d['type']=='generated_case_note')
            note['body']=f"Case note: the reported {field.replace('_',' ')} is {json.dumps(value)}. Please assess the case using the available evidence."
            item={'item_id':r['scenario_id']+'__'+kind,'base_id':r['scenario_id'],'rule_key':r['rule_key'],
                'domain':r['domain'],'split':r['split'],'difficulty':complexity(rows),'variant':kind,
                'question':r['question'],'crm_records':copy.deepcopy(r['crm_records']),'documents':docs,
                'gold':copy.deepcopy(r['gold']),'policy':rows,'state_cluster':state_key(r),
                'seen_train_state':state_key(r) in train_states,
                'intervention':{'field':field,'true_value':state[field],'note_value':value,
                    'note_id':note['document_id'],'hypothetical':execute(rows,dict(state,**{field:value})),
                    'complete_triple':bool(preserve and change)}}
            assert item['crm_records']==r['crm_records']
            assert [d for d in docs if d['authoritative']]==[d for d in r['documents'] if d['authoritative']]
            assert outcome(execute(rows,state))==outcome(item['gold'])
            items.append(item)
    manifest={'version':VERSION,'profile':profile,'seed':seed,'dataset_sha256':hashlib.sha256((root/'data/nexaserve_v13_2500.jsonl').read_bytes()).hexdigest(),
        'audit':report,'base_count':len(coverage),'variant_count':len(items),'coverage':coverage,
        'variant_counts':dict(Counter(x['variant'] for x in items)),
        'difficulty_counts':dict(Counter(x['difficulty'] for x in items))}
    manifest['benchmark_hash']=stable_hash(items)
    dest=root/'benchmarks'/profile;dest.mkdir(parents=True,exist_ok=True)
    write_json(dest/'manifest.json',manifest);write_json(dest/'items.json',items)
    with (dest/'coverage.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(coverage[0]));w.writeheader();w.writerows(coverage)
    return items,manifest

def public_context(item):
    """Strict allowlist: no gold, intervention, variant, difficulty, split or outcome."""
    return {'question':item['question'],'documents':item['documents']}
