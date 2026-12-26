import json
import os
import unittest
from unittest.mock import AsyncMock, patch
from uuid import UUID
import httpx
from fastapi.testclient import TestClient
from main import app
import accounts

USER={'id':'11111111-1111-4111-8111-111111111111','email':'test@example.test'}
PRO={'display_name':'Test','preferences':{},'mode':'demo','remember_history':True}
HEAD={'X-PGSweetPG-Account':'1','Origin':'https://pgsweetpg.ash99.dev'}
ENV={'SUPABASE_URL':'https://sample.supabase.co','SUPABASE_PUBLISHABLE_KEY':'sb_publishable_test'}
def resp(data=None,status=200):
    return httpx.Response(status,json=data) if data is not None else httpx.Response(status)

class AccountTests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(app,base_url='https://pgsweetpg.ash99.dev')
        self.env=patch.dict(os.environ,ENV,clear=True);self.env.start();self.addCleanup(self.env.stop)

    def test_disabled_and_csrf(self):
        r=self.client.post('/api/account/session')
        self.assertEqual(r.status_code,403)
        r=self.client.post('/api/account/session',headers={**HEAD,'Origin':'https://other.example'})
        self.assertEqual(r.status_code,403)
        with patch.dict(os.environ,{'SUPABASE_PUBLISHABLE_KEY':'sb_secret_wrong'}):
            self.assertFalse(accounts.enabled())
            self.assertEqual(self.client.post('/api/account/session',headers=HEAD).status_code,503)

    def test_sign_in_cookie_and_no_credential_echo(self):
        token={'access_token':'access-example','refresh_token':'refresh-example','expires_in':3600}
        with patch.object(accounts,'remote',AsyncMock(return_value=resp(token))) as fn:
            r=self.client.post('/api/account/login',headers=HEAD,json={'email':USER['email'],'password':'test-password'})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json(),{'ok':True})
        self.assertIn('HttpOnly',r.headers['set-cookie'])
        self.assertIn('Secure',r.headers['set-cookie'])
        self.assertEqual(r.headers['cache-control'],'no-store')
        self.assertNotIn('access-example',r.text)
        self.assertEqual(fn.call_args.kwargs['params'],{'grant_type':'password'})
        invalid=self.client.post('/api/account/login',headers=HEAD,json={'email':'a','password':'P@ss'})
        self.assertEqual(invalid.status_code,422)
        self.assertNotIn('P@ss',invalid.text)

    def test_unauthenticated_storage_denied(self):
        r=self.client.post('/api/account/history',headers=HEAD,json={'query':'under 10k'})
        self.assertEqual(r.status_code,401)

    def test_history_uses_verified_identity_and_server_results(self):
        self.client.cookies.set(accounts.ACCESS,'token')
        with patch.object(accounts,'remote',AsyncMock(side_effect=[resp(USER),resp(status=201),resp([PRO]),resp(status=201)])) as fn:
            r=self.client.post('/api/account/history',headers=HEAD,json={'query':'test query','preferences':{'city':'Hyderabad'},'user_id':'attacker','result_ids':['fake']})
            self.assertEqual(r.status_code,200)
            body=fn.call_args.args[4]
            self.assertEqual(body['user_id'],USER['id'])
            self.assertEqual(body['result_count'],15)
            self.assertNotIn('fake',body['result_ids'])
            self.assertEqual(fn.call_args.args[2],'token')

    def test_history_requires_opt_in(self):
        self.client.cookies.set(accounts.ACCESS,'token')
        mock=AsyncMock(side_effect=[resp(USER),resp(status=201),resp([{**PRO,'remember_history':False}])])
        with patch.object(accounts,'remote',mock):
            r=self.client.post('/api/account/history',headers=HEAD,json={'query':'private query'})
        self.assertEqual(r.json(),{'saved':False});self.assertEqual(mock.call_count,3)

    def test_refresh_uses_verified_auth_user(self):
        self.client.cookies.set(accounts.REFRESH,'refresh')
        with patch.object(accounts,'remote',AsyncMock(side_effect=[resp({'access_token':'new','refresh_token':'new-refresh','expires_in':3600}),resp(USER),resp(status=201),resp([PRO]),resp([]),resp([])])):
            r=self.client.post('/api/account/session',headers=HEAD)
        self.assertEqual(r.status_code,200);self.assertEqual(r.json()['user']['id'],USER['id']);self.assertIn('HttpOnly',r.headers['set-cookie'])

    def test_shortlist_invalid_id_and_scope(self):
        self.client.cookies.set(accounts.ACCESS,'token')
        with patch.object(accounts,'remote',AsyncMock(return_value=resp(USER))) as fn:
            r=self.client.post('/api/account/shortlist',headers=HEAD,json={'listing_id':'not-real','mode':'live','saved':True})
        self.assertEqual(r.status_code,400);self.assertEqual(fn.call_count,1)
        with patch.object(accounts,'remote',AsyncMock(side_effect=[resp(USER),resp(status=204)])) as fn:
            r=self.client.post('/api/account/history/delete',headers=HEAD,json={'id':str(UUID(int=1))})
            self.assertEqual(r.status_code,200)
            self.assertEqual(fn.call_args.args[3]['user_id'],'eq.'+USER['id'])
