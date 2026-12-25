import unittest, json, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import *

class EngineTests(unittest.TestCase):
    def setUp(self):
        self.data=json.loads((Path(__file__).resolve().parents[1]/'data/demo.json').read_text()); self.p=default_preferences()
    def test_cities(self):
        self.assertEqual(set(r['city'] for r in self.data),set(CITIES)); self.assertTrue(all(r['is_demo'] for r in self.data))
    def test_parse(self):
        p,_=extract_query('Bangalore Whitefield under 15k, double sharing, metro nearby'); self.assertEqual(p['city'],'Bengaluru'); self.assertEqual(p['max_rent'],15000); self.assertEqual(p['room_type'],'double'); self.assertIn('metro',p['nearby']); self.assertEqual(p['office'],CITIES['Bengaluru']['areas']['Whitefield'])
    def test_distance_not_budget(self):
        p,_=extract_query('within 3 km'); self.assertEqual(p['max_distance'],3); self.assertIsNone(p['max_rent'])
    def test_hard_constraints(self):
        p,_=extract_query('Hyderabad near HITEC City under 12k, single room, need Wi-Fi'); results=rank_listings(self.data,p); self.assertTrue(results)
        self.assertTrue(all(r['rent']<=12000 and r['room_type']=='single' and r['amenities']['wifi'] is True for r in results))
        self.assertEqual([r['score'] for r in results],sorted([r['score'] for r in results],reverse=True))
    def test_unknown_is_not_true(self):
        pg={**self.data[0],'rent':None,'amenities':{'wifi':None}}; p={**self.p,'max_rent':12000,'required':['wifi']}
        self.assertEqual(rank_listings([pg],p),[]); p['include_unknown']=True; result=rank_listings([pg],p)[0]; self.assertIn('rent',result['unknown_constraints']); self.assertIn('Wi-Fi',result['unknown_constraints'])
        pg['amenities']['wifi']=False; self.assertEqual(rank_listings([pg],p),[])
    def test_weights_and_ranking(self):
        a={**self.data[0],'rent':5000,'coords':[17.47,78.4]}; b={**self.data[0],'id':'b','rent':15000,'coords':[17.44,78.38]}; p={**self.p,'office':[17.44,78.38]}; p['weights']={k:0 for k in FEATURES}; p['weights']['rent']=100
        self.assertEqual(rank_listings([a,b],p)[0]['id'],a['id']); p['weights']['rent']=0;p['weights']['distance']=100;self.assertEqual(rank_listings([a,b],p)[0]['id'],b['id'])
    def test_feedback(self):
        a={**self.data[0],'rent':5000}; b={**a,'rent':18000}; w=learn_weights(self.p,a,b);self.assertGreater(w['rent'],self.p['weights']['rent']); self.assertAlmostEqual(sum(w.values()),100,delta=.05)
    def test_haversine(self):
        self.assertAlmostEqual(haversine([0,0],[0,1]),111.195,places=2)
    def test_sort_unknown_last(self):
        p={**self.p,'sort':'rent'}; r=rank_listings(self.data,p);self.assertIsNone(r[-1]['rent'])
    def test_normalize_invalid(self):
        p=normalize_preferences({'city':'other','max_rent':'garbage','required':['wifi',{},'fake'],'office':['x','y']});self.assertEqual(p['city'],'Hyderabad');self.assertIsNone(p['max_rent']);self.assertEqual(p['required'],['wifi']);self.assertIsNone(p['office'])
if __name__=='__main__':unittest.main()
