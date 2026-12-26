import unittest
from fastapi.testclient import TestClient
from main import app
from unittest.mock import patch
from chat_actions import MapAction

class ChatActionsTests(unittest.TestCase):
    def setUp(self):
        self.c=TestClient(app)
    def ask(self,query,limit=None,preferences=None):
        with patch('llm.enabled',return_value=False):
            r=self.c.post('/api/chat',json={'query':query,'mode':'demo','view_limit':limit,'preferences':preferences or {'city':'Hyderabad','office':[17.447,78.376]}})
        self.assertEqual(r.status_code,200)
        return r.json()
    def test_limit_focus_all(self):
        r=self.ask('Show top 5')
        self.assertEqual(r['view']['total'],15)
        self.assertEqual(r['view']['limit'],5)
        self.assertEqual(len(r['results']),5)
        focused=self.ask('Highlight result 2',5,r['preferences'])
        self.assertEqual(focused['view']['focus_id'],r['results'][1]['id'])
        self.assertEqual(focused['view']['map_action'],'focus')
        all_results=self.ask('Show all results',5,r['preferences'])
        self.assertEqual(len(all_results['results']),15)
        self.assertIsNone(all_results['view']['limit'])
    def test_rank_invalid(self):
        r=self.ask('Highlight result 9',3)
        self.assertIsNone(r['view']['focus_id'])
        self.assertIn('not in',r['view']['message'])
    def test_sort_and_zoom(self):
        r=self.ask('Sort by nearest office')
        self.assertEqual(r['preferences']['sort'],'distance')
        self.assertEqual(self.ask('Zoom to my office')['view']['map_action'],'office')
    def test_detail(self):
        r=self.ask('Open details of second result',3)
        self.assertTrue(r['view']['open_detail'])
        self.assertEqual(r['view']['focus_id'],r['results'][1]['id'])
    def test_model_cannot_supply_id(self):
        with self.assertRaises(ValueError):
            MapAction.model_validate({'kind':'focus','number':1,'id':'made-up'})
