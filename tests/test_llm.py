import json
import os
import unittest
from unittest.mock import patch, AsyncMock, MagicMock
import httpx
from fastapi.testclient import TestClient
from engine import default_preferences
from llm import apply_patch, PreferencePatch
import llm
from main import app

class GeminiTests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(app)

    def test_patch_keeps_prior_and_rejects_facts(self):
        p=default_preferences();p.update(max_rent=12000,required=['wifi'])
        new,changed=apply_patch({'city':'Bengaluru','office_label':'Whitefield','preferred':['food']},p)
        self.assertEqual(new['required'],['wifi'])
        self.assertEqual(new['max_rent'],12000)
        self.assertEqual(new['office_label'],'Whitefield')
        self.assertIn('office',changed)
        for bad in ({'property_price':100}, {'max_rent':'5000'}, {'office_label':'Fake'}, {'required':['made-up']}, {'max_rent':-1}):
            with self.assertRaises(ValueError): apply_patch(bad,p)

    def test_production_gate(self):
        with patch.dict(os.environ,{'GEMINI_API_KEY':'test-key','VERCEL':'1','AI_ACCESS_CODE':''},clear=True):
            self.assertFalse(llm.enabled())
            with patch.object(llm,'extract',AsyncMock()) as fn:
                r=self.client.post('/api/parse',json={'query':'under 10k'})
                self.assertEqual(r.json()['parser'],'Local rules');fn.assert_not_called()

    def test_mocked_gemini_rest_and_chat(self):
        code='test-access-code-12345678901234'
        env={'GEMINI_API_KEY':'test-key','VERCEL':'1','AI_ACCESS_CODE':code,'GEMINI_MODEL':'gemini-test'}
        fake=httpx.Response(200,json={'candidates':[{'content':{'parts':[{'text':json.dumps({'max_rent':12000,'room_type':'single','required':['wifi']})}]}}]},request=httpx.Request('POST','https://generativelanguage.googleapis.com'))
        mock_client=MagicMock();mock_client.post=AsyncMock(return_value=fake)
        context=MagicMock();context.__aenter__=AsyncMock(return_value=mock_client);context.__aexit__=AsyncMock(return_value=False)
        with patch.dict(os.environ,env,clear=True),patch.object(llm.httpx,'AsyncClient',return_value=context),patch.object(llm,'reserve_call',return_value=True):
            denied=self.client.post('/api/parse',json={'query':'single room'})
            self.assertEqual(denied.json()['parser'],'Local rules');mock_client.post.assert_not_called()
            res=self.client.post('/api/chat',headers={'X-AI-Access-Code':code},json={'query':'single room under 12k','mode':'demo'}).json()
            self.assertEqual(res['parser'],'Gemini')
            self.assertEqual(res['preferences']['max_rent'],12000)
            self.assertIn('fictional',res['reply'])
            self.assertNotIn('test-key',json.dumps(res))
            args,kwargs=mock_client.post.call_args
            self.assertIn('gemini-test:generateContent',args[0])
            self.assertEqual(kwargs['headers']['x-goog-api-key'],'test-key')
            self.assertIn('responseJsonSchema',kwargs['json']['generationConfig'])

    def test_bad_provider_response_falls_back(self):
        with patch.dict(os.environ,{'GEMINI_API_KEY':'test-key'},clear=True),patch.object(llm,'extract',side_effect=ValueError('bad response')):
            r=self.client.post('/api/parse',json={'query':'under 10k'}).json()
            self.assertEqual(r['parser'],'Local rules');self.assertEqual(r['preferences']['max_rent'],10000)
