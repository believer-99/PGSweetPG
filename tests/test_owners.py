"""Public owner offers only after moderation; no production writes."""
import unittest
from datetime import date,timedelta
from unittest.mock import AsyncMock,patch
from fastapi.testclient import TestClient
import owners,accounts,moderation,facts
from main import app

ID='owner-11111111-1111-4111-8111-111111111111'
OFFER={'name':'Synthetic Owner Test PG','city':'Hyderabad','area':'Madhapur','coords':[17.44,78.38],'rent':8500,'deposit':3000,'room_type':'double','gender':'unisex','amenities':{'wifi':True},'availability':True}
def row(days=0):
    return {'listing_id':ID,'data':OFFER,'observed_on':(owners.today()-timedelta(days=days)).isoformat(),'approved_at':'2026-12-27T00:00:00+00:00'}
class OwnerTests(unittest.TestCase):
    def test_validate_offer_and_expiry(self):
        self.assertEqual(owners.normalize(row())['rent'],8500)
        self.assertIsNone(owners.normalize(row(15))['availability'])
        stale=owners.normalize(row(91));self.assertIsNone(stale['rent']);self.assertTrue(stale['amenities']['wifi'])
        self.assertIsNone(owners.normalize({**row(),'data':{**OFFER,'phone':'private'}}))
        with self.assertRaises(ValueError):owners.clean({**OFFER,'coords':[0,0]})
        with self.assertRaises(ValueError):owners.clean({**OFFER,'amenities':{'wifi':'yes'}})
    def test_public_owner_offer_rankable_not_demo(self):
        client=TestClient(app)
        with patch.object(owners,'snapshot',AsyncMock(return_value=([row()],True))),patch.object(facts,'snapshot',AsyncMock(return_value=([],True))):
            live=client.post('/api/search',json={'mode':'live','preferences':{'city':'Hyderabad','max_rent':9000,'required':['wifi']}}).json()['results']
            self.assertIn(ID,[r['id'] for r in live]);self.assertEqual(next(r for r in live if r['id']==ID)['rent'],8500)
            demo=client.post('/api/search',json={'mode':'demo'}).json()['results'];self.assertNotIn(ID,[r['id'] for r in demo])
    def test_submit_consent_and_review_auth(self):
        c=TestClient(app)
        payload={'offer':OFFER,'observed_on':owners.today().isoformat(),'evidence_note':'Synthetic test note about owner permission','publish_consent':True}
        with patch.object(accounts,'require_identity',AsyncMock(return_value=('t',{'id':'u'}))),patch.object(moderation,'rpc',AsyncMock(return_value='uuid')) as rpc:
            self.assertEqual(c.post('/api/account/owners/submit',json=payload).json()['status'],'pending')
            self.assertEqual(rpc.call_args.args[0],'pg_submit_owner_listing')
            self.assertEqual(c.post('/api/account/owners/submit',json={**payload,'publish_consent':False}).status_code,400)
            with patch.object(moderation,'is_moderator',AsyncMock(return_value=False)):
                self.assertEqual(c.post('/api/account/owners/review',json={'id':ID[6:],'decision':'approve','note':'Reviewed evidence'}).status_code,403)
