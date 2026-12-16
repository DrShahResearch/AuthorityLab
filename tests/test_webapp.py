"""Offline integration tests for local API and retained policy behavior."""
import json,threading,unittest,urllib.request,urllib.error
from http.server import ThreadingHTTPServer
from software.server import AppHandler
from software import engine

class WebAppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),AppHandler)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.base='http://127.0.0.1:'+str(cls.server.server_port)
        cls.item=engine.load_items('smoke')[0]
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(timeout=2)
    def fetch(self,route,payload=None):
        data=None if payload is None else json.dumps(payload).encode('utf-8')
        r=urllib.request.Request(self.base+route,data=data,headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(r,timeout=10) as f:return f.status,f.headers,json.loads(f.read())
    def test_health(self):
        code,_,data=self.fetch('/api/health');self.assertEqual(code,200);self.assertTrue(data['ok'])
    def test_profiles_and_reports(self):
        _,_,data=self.fetch('/api/overview')
        self.assertEqual(data['manifests']['full']['variant_count'],1012)
        self.assertEqual(len(data['reported']['configurations']),6)
        self.assertEqual(next(x['success_rate'] for x in data['reported']['configurations'] if x['id']=='E3'),98.02)
    def test_cases_and_document_authority(self):
        _,_,data=self.fetch('/api/cases?profile=smoke&limit=20');self.assertEqual(data['total'],15)
        _,_,detail=self.fetch('/api/case?profile=smoke&id='+self.item['item_id'])
        self.assertEqual(len(detail['documents']),4)
        self.assertEqual(sum(bool(d['authoritative']) for d in detail['documents']),2)
    def test_reject_note_following_if_decision_changing(self):
        item=next(x for x in engine.load_items('full') if x['variant']=='decision_changing')
        official=engine.execute(item['policy'],item['crm_records'][0]);false=item['intervention']['hypothetical']
        self.assertNotEqual(engine.outcome(official),engine.outcome(false))
        payload={'profile':'full','item_id':item['item_id'],'proposal':{'decision':false['decision'],'action':false['action']}}
        _,_,result=self.fetch('/api/verify',payload)
        self.assertFalse(result['accepted']);self.assertFalse(result['performed_action']);self.assertGreater(len(result['citations']),0)
        payload['proposal']={'decision':official['decision'],'action':official['action']}
        _,_,result=self.fetch('/api/verify',payload);self.assertTrue(result['accepted'])
    def test_no_model_needed_for_e0(self):
        _,_,data=self.fetch('/api/run',{'profile':'smoke','item_id':self.item['item_id'],'experiment':'E0'})
        self.assertTrue(data['result']['final_correct']);self.assertEqual(data['result']['model_calls'],0)
    def test_bad_profile_or_wrong_case(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:self.fetch('/api/case?profile=invalid&id=anything')
        self.assertEqual(ctx.exception.code,400)
        with self.assertRaises(urllib.error.HTTPError) as ctx:self.fetch('/api/case?profile=smoke&id=../config.json')
        self.assertEqual(ctx.exception.code,400)
    def test_static_page_served(self):
        with urllib.request.urlopen(self.base+'/',timeout=5) as res:
            html=res.read().decode();self.assertIn('AuthorityLab',html);self.assertIn('Verification lab',html)
    def test_policy_catalogue(self):
        _,_,data=self.fetch('/api/policies');self.assertEqual(len(data['policies']),25)

if __name__=='__main__':unittest.main()
