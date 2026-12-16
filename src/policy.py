"""Strict interpreter for the 25 supplied NexaServe v1.3 policy excerpts.
No eval, model calls or gold labels are used to execute a policy.
"""
import re

OPS = {'equals': lambda a,b:a==b, 'is at least':lambda a,b:a>=b,
       'is at most':lambda a,b:a<=b, 'is less than':lambda a,b:a<b,
       'is greater than':lambda a,b:a>b}

def field_name(s):
    return s.strip().lower().replace(' ', '_')

def literal(s):
    if s.lower() in ('true','false'): return s.lower()=='true'
    try: return float(s) if '.' in s else int(s)
    except ValueError: return s

def policy_text(record):
    return next(d['body'] for d in record['documents'] if d['type']=='policy_excerpt')

def parse_policy(text):
    rows=[]
    for line in text.splitlines():
        m=re.match(r'\d+\. If (.*), decision=(\w+); action=(\w+)\.',line)
        if not m: continue
        condition,decision,action=m.groups(); terms=[]
        if condition!='otherwise':
            for term in condition.split(' AND '):
                t=re.fullmatch(r'(.+?) (equals|is at least|is at most|is less than|is greater than) (.+)',term)
                if not t: raise ValueError('Unsupported policy condition: '+term)
                left,op,right=t.groups()
                # Title-cased RHS denotes a second field; lowercase strings are categorical constants.
                terms.append((field_name(left),op,field_name(right) if right[0].isupper() else literal(right),right[0].isupper()))
        rows.append({'terms':terms,'decision':decision,'action':action})
    if not rows or rows[-1]['terms']: raise ValueError('Policy lacks final otherwise row')
    return rows

def required_fields(rows):
    return sorted({t[0] for r in rows for t in r['terms']} | {t[2] for r in rows for t in r['terms'] if t[3]})

def execute(rows,state):
    missing=[f for f in required_fields(rows) if f not in state or state[f] is None]
    if missing: raise ValueError('Missing policy inputs: '+', '.join(missing))
    for i,row in enumerate(rows):
        if all(OPS[op](state[left],state[right] if rhs_field else right) for left,op,right,rhs_field in row['terms']):
            return {'decision':row['decision'],'action':row['action'],'matched_row':i}
    raise ValueError('No policy outcome')

def outcome(x):
    return x.get('decision'),x.get('action')

def complexity(rows):
    compound=any(len(r['terms'])>1 for r in rows)
    return 'hard' if compound and len(rows)>=3 else 'medium' if compound or len(rows)>=3 else 'easy'
