import os,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from main import app

class ApiTests(unittest.TestCase):
    def setUp(self): self.client=TestClient(app)
    def test_home_and_assets(self):
        self.assertEqual(self.client.get('/').status_code,200)
        for file in ('app.js','style.css','vendor/leaflet.js','vendor/leaflet.css'):
            self.assertEqual(self.client.get('/static/'+file).status_code,200)
    def test_health(self):
        r=self.client.get('/api/health');self.assertEqual(r.status_code,200);d=r.json();self.assertEqual(d['status'],'ok');self.assertEqual(d['demo_count'],75);self.assertGreaterEqual(d['live_count'],582 - d['sources']['candidate_links']);self.assertEqual(d['sources']['registry_imported'],300);self.assertEqual(d['sources']['osm_count'],282)
    def test_config(self):
        r=self.client.get('/api/config').json();self.assertEqual(len(r['cities']),5);self.assertEqual(r['demo_count'],75)
    def test_parse_search_feedback(self):
        with patch.dict(os.environ,{'OPENAI_API_KEY':''}):
            parsed=self.client.post('/api/parse',json={'query':'Hyderabad HITEC City under 12k, single room, need Wi-Fi'});self.assertEqual(parsed.status_code,200);pref=parsed.json()['preferences']
        r=self.client.post('/api/search',json={'preferences':pref});self.assertEqual(r.status_code,200);self.assertTrue(r.json()['results'])
        r=self.client.post('/api/search',json={'preferences':{'city':'Hyderabad'}}).json();self.assertEqual(len(r['results']),15)
        a,b=r['results'][:2];f=self.client.post('/api/feedback',json={'preferences':r['preferences'],'chosen_id':a['id'],'rejected_id':b['id']});self.assertEqual(f.status_code,200);self.assertAlmostEqual(sum(f.json()['weights'].values()),100,delta=.05)
    def test_live_separation(self):
        r=self.client.post('/api/search',json={'mode':'live'}).json();self.assertTrue(all(not a['is_demo'] for a in r['results']))
    def test_reject_invalid_dataset(self): self.assertEqual(self.client.post('/api/search',json={'mode':'invalid'}).status_code,400)
if __name__=='__main__':unittest.main()
