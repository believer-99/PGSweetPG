import json, unittest
from pathlib import Path
from engine import *
from fastapi.testclient import TestClient
from main import app
DATA=json.loads((Path(__file__).resolve().parents[1]/'data/demo.json').read_text())

class RecommendationTests(unittest.TestCase):
    def setUp(self):
        self.p=normalize_preferences({'office':CITIES['Hyderabad']['center'],'preferred':['wifi','ac'],'nearby':['metro'],'max_rent':16000})
        self.client=TestClient(app)

    def test_information_selection_is_deterministic_eligible_and_nonrepeating(self):
        pair=informative_pair(DATA,self.p)
        self.assertIsNotNone(pair)
        self.assertEqual(pair,informative_pair(DATA,self.p))
        eligible={r['id'] for r in rank_listings(DATA,self.p)}
        self.assertTrue(set(pair[:2])<=eligible)
        next_pair=informative_pair(DATA,self.p,[pair[:2]])
        self.assertNotEqual(set(pair[:2]),set(next_pair[:2]))
        self.assertGreater(pair[2],0)

    def test_shared_evidence_and_no_signal(self):
        a={**DATA[0],'rent':None,'amenities':{'wifi':None,'ac':True},'nearby':{'metro':None}}
        b={**a,'id':'b','rent':8000,'amenities':{'wifi':True,'ac':True},'nearby':{'metro':1}}
        d=pair_delta(self.p,a,b)
        self.assertEqual(d['rent'],0)
        self.assertEqual(d['amenities'],0)
        self.assertEqual(d['lifestyle'],0)
        self.assertEqual(learn_weights(self.p,a,a),self.p['weights'])
        self.assertIsNone(informative_pair([a,{**a,'id':'b'}],{**self.p,'include_unknown':True}))

    def test_partial_missing_and_explanations(self):
        a={**DATA[0],'amenities':{'wifi':True,'ac':None}}
        p={**self.p,'include_unknown':True}
        row=rank_listings([a],p)[0]
        self.assertGreater(row['uncertainty_penalty'],0)
        self.assertAlmostEqual(clamp((sum(row['contributions'].values())-row['uncertainty_penalty']-row['constraint_penalty'])/100)*100,row['score'],delta=.1)

    def test_api_and_constraint_enforcement(self):
        r=self.client.post('/api/compare',json={'preferences':self.p,'mode':'demo'}); self.assertEqual(r.status_code,200)
        a,b=r.json()['pair']
        r=self.client.post('/api/feedback',json={'preferences':self.p,'chosen_id':a,'rejected_id':b}); self.assertEqual(r.status_code,200)
        self.assertTrue(r.json()['updated'])
        self.assertAlmostEqual(sum(r.json()['weights'].values()),100,delta=.05)
        r=self.client.post('/api/feedback',json={'preferences':{**self.p,'max_rent':1},'chosen_id':a,'rejected_id':b}); self.assertEqual(r.status_code,400)
