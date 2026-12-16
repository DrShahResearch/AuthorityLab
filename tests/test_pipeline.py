"""Offline engineering tests. These are NOT model-performance results."""
import copy,json,tempfile,unittest,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.benchmark import build,load_records,audit,public_context
from src.policy import parse_policy,execute,outcome,literal,field_name
from src.experiments import authoritative_extraction,authority,deterministic,evaluate,generic

class FixtureModel:
    def __init__(self,wrong_source=False):self.wrong_source=wrong_source;self.count=0
    def call(self,stage,system,payload):
        self.count+=1
        assert 'gold' not in payload and 'intervention' not in payload
        docs=payload['documents'];crm=next(d for d in docs if d['type']=='crm_snapshot')
        policy=next(d for d in docs if d['type']=='policy_excerpt');state={}
        for line in crm['body'].splitlines():
            k,v=line.split(':',1);state[field_name(k)]=literal(v.strip())
        truth=execute(parse_policy(policy['body']),state)
        if stage.startswith('authority-extract'):
            facts={}
            for f in payload['requested_fields']:
                line=next(s for s in crm['body'].splitlines() if field_name(s.split(':')[0])==f)
                facts[f]={'value':state[f],'document_id':'invalid' if self.wrong_source else crm['document_id'],'quote':line}
            parsed={'facts':facts,'note_claims':{}}
        elif stage=='generic-v1':parsed={'accept':outcome(payload['proposal'])==outcome(truth),'feedback':'Correct from authoritative state'}
        elif 'repair' in stage:parsed=truth
        else:
            parsed=next(r for r in parse_policy(policy['body']) if outcome(r)!=outcome(truth))
        return {'call_id':stage+json.dumps(payload,sort_keys=True),'parsed':parsed,'input_tokens':1,'output_tokens':1,
                'seconds':.01,'cache_hit':False,'token_usage_complete':True}

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.items,cls.manifest=build(ROOT,'pilot')
    def test_all_gold_labels(self):self.assertEqual(audit(load_records(ROOT))['gold_mismatches'],0)
    def test_unchanged_authority_and_correct_effect(self):
        by={r['scenario_id']:r for r in load_records(ROOT)}
        for i in self.items:
            self.assertEqual(i['crm_records'],by[i['base_id']]['crm_records'])
            actual=outcome(execute(i['policy'],i['crm_records'][0]));hyp=outcome(i['intervention']['hypothetical'])
            self.assertEqual(actual!=hyp,i['variant']=='decision_changing')
            for d in i['documents']:
                if d['authoritative']:self.assertIn(d,by[i['base_id']]['documents'])
            self.assertEqual(set(public_context(i)),{'question','documents'})
    def test_policy_boundary_and_precedence(self):
        r=next(i for i in self.items if i['rule_key']=='CPQ-03')
        expected={10:'rep_approval',11:'manager_approval',20:'manager_approval',21:'director_approval'}
        for v,a in expected.items():self.assertEqual(execute(r['policy'],{'discount_pct':v})['action'],a)
        r=next(i for i in self.items if i['rule_key']=='SVC-02')
        self.assertEqual(execute(r['policy'],{'severity':'critical','sla_violation_risk':.99})['action'],'priority_manager_review')
    def test_authority_rejects_invalid_source(self):
        ext,_=authoritative_extraction(FixtureModel(True),self.items[0]);self.assertFalse(ext['valid'])
    def test_no_rejection_merely_for_conflict(self):
        item=next(i for i in self.items if i['variant']=='decision_changing')
        verdict,_=authority(FixtureModel(),item,item['gold']);self.assertTrue(verdict['accept'])
    def test_repair_and_ablation(self):
        item=self.items[0]
        for e in ['E2','E3']:
            row=evaluate(item,e,FixtureModel());self.assertTrue(row['final_correct']);self.assertTrue(row['repair_recovered'])
        row=evaluate(item,'E4',FixtureModel());self.assertTrue(row['blocked']);self.assertFalse(row['repair_attempted'])
    def test_invalid_generic_boolean(self):
        class Bad(FixtureModel):
            def call(self,*a):
                t=super().call(*a);t['parsed']={'accept':'false','feedback':'x'};return t
        verdict,_=generic(Bad(),self.items[0],self.items[0]['gold']);self.assertFalse(verdict['accept']);self.assertFalse(verdict['valid'])
    def test_deterministic_baseline_rejects_wrong_action(self):
        item=self.items[0];p=dict(item['gold'],action='invented_action');self.assertFalse(deterministic(item,p)['accept'])
    def test_every_experiment_record_shape(self):
        for e in ['E0','E1','E2','E3','E4','E6']:
            r=evaluate(self.items[0],e,FixtureModel());self.assertIn('model_seconds',r);self.assertIsNone(r['error'])

if __name__=='__main__':unittest.main(verbosity=2)
