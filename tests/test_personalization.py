import unittest
from unittest.mock import AsyncMock,patch
from fastapi.testclient import TestClient
from main import app
import personalization as learning,accounts,moderation,sources
from engine import normalize_preferences,informative_pair,DEFAULT_WEIGHTS
class LearningTests(unittest.TestCase):
    def test_metrics_ignore_ties_and_separate_modes(self):
        r=learning.summarize_events([{'city':'Pune','mode':'demo','static_correct':True,'personalized_correct':None},{'city':'Pune','mode':'demo','static_correct':False,'personalized_correct':True},{'city':'Pune','mode':'live','static_correct':False,'personalized_correct':False}])
        self.assertEqual(r['Pune','demo']['static_accuracy'],.5);self.assertEqual(r['Pune','demo']['personalized_accuracy'],1)
        self.assertEqual(r['Pune','live']['comparisons'],1)
    def test_feedback_validates_pair_and_persists_only_opted_in(self):
        p=normalize_preferences({'city':'Hyderabad','office':[17.447,78.376],'preferred':['wifi','food']});a,b,_=informative_pair(sources.load('demo'),p)
        c=TestClient(app);payload={'preferences':p,'chosen_id':a,'rejected_id':b,'mode':'demo'}
        with patch.object(accounts,'require_identity',AsyncMock(return_value=('token',{'id':'u'}))),patch.object(accounts,'db',AsyncMock(return_value=[])),patch.object(moderation,'rpc',AsyncMock(return_value=1)) as rpc:
            with patch.object(learning,'enabled',AsyncMock(return_value=False)):self.assertEqual(c.post('/api/account/learning/feedback',json=payload).status_code,403)
            with patch.object(learning,'enabled',AsyncMock(return_value=True)):
                res=c.post('/api/account/learning/feedback',json=payload);self.assertEqual(res.status_code,200);self.assertTrue(res.json()['stored'])
                saved=rpc.call_args.args[2];self.assertEqual(saved['p_mode'],'demo');self.assertNotIn('office',saved);self.assertIn('p_delta',saved);self.assertAlmostEqual(sum(saved['p_weights'].values()),100,delta=.1)
                self.assertEqual(c.post('/api/account/learning/feedback',json={**payload,'preferences':{**p,'max_rent':1}}).status_code,400)
