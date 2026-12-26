import unittest
from datetime import date,datetime,timedelta
from zoneinfo import ZoneInfo
from unittest.mock import AsyncMock,patch
from fastapi.testclient import TestClient
from main import app
import accounts,facts,moderation,sources
from entity_resolution import propose,score_pair

TODAY=datetime.now(ZoneInfo('Asia/Kolkata')).date()
LIVE=next(r for r in sources.load('live') if r['city']=='Hyderabad')
def fact(field,value,days=0,listing_id=LIVE['id']):
    return {'listing_id':listing_id,'field_key':field,'value':value,'observed_on':(TODAY-timedelta(days=days)).isoformat(),
            'approved_at':TODAY.isoformat()+'T12:00:00+00:00','evidence_type':'visit'}

class FactTests(unittest.TestCase):
    def test_typed_validation(self):
        self.assertTrue(facts.valid_value('rent',10000,'Hyderabad'))
        for v in (True,'10000',-1,1000001,1.5,10**400,float('nan')):
            self.assertFalse(facts.valid_value('rent',v,'Hyderabad'))
        self.assertTrue(facts.valid_value('wifi',False,'Hyderabad'))
        self.assertFalse(facts.valid_value('wifi','yes','Hyderabad'))
        self.assertFalse(facts.valid_value('coords',[10**400,0],'Hyderabad'))
        self.assertFalse(facts.valid_value('coords',[0,0],'Hyderabad'))
        self.assertTrue(facts.valid_value('coords',facts.CITIES['Hyderabad']['center'],'Hyderabad'))
    def test_overlay_and_expiration(self):
        row={**LIVE,'rent':11000,'amenities':{'wifi':False},'availability':True}
        changed=facts.apply([row],[fact('rent',8000),fact('wifi',True),fact('availability',True,15),fact('deposit',5000,91)],TODAY)[0]
        self.assertEqual(changed['rent'],8000);self.assertTrue(changed['amenities']['wifi'])
        self.assertIsNone(changed['availability']);self.assertIsNone(changed['deposit'])
        self.assertTrue(changed['contribution_evidence']['availability']['stale'])
        self.assertFalse(changed['contribution_evidence']['wifi']['stale'])
        self.assertEqual(row['rent'],11000);self.assertFalse(row['amenities']['wifi'])
        self.assertNotIn('contribution_evidence',row)
        self.assertIsNone(facts.apply([row],[fact('rent',8000,91)],TODAY)[0]['rent'])
    def test_location_and_demo(self):
        center=facts.CITIES['Hyderabad']['center']
        updated=facts.apply([LIVE],[fact('coords',center)],TODAY)[0]
        self.assertEqual(updated['coords'],center);self.assertIn('metro',updated['nearby'])
        demo=sources.load('demo')[0]
        self.assertEqual(facts.apply([demo],[fact('rent',9999,listing_id=demo['id'])],TODAY),[demo])
    def test_live_filter_and_chat(self):
        client=TestClient(app)
        with patch.object(facts,'snapshot',AsyncMock(return_value=([fact('rent',8000),fact('wifi',True)],True))):
            r=client.post('/api/search',json={'mode':'live','preferences':{'city':'Hyderabad','max_rent':9000,'required':['wifi']}}).json()
            self.assertIn(LIVE['id'],[x['id'] for x in r['results']]);self.assertTrue(r['contributions_available'])
            self.assertEqual(next(x for x in r['results'] if x['id']==LIVE['id'])['rent'],8000)
            chat=client.post('/api/chat',json={'mode':'live','query':'Show all results','preferences':{'city':'Hyderabad','max_rent':9000,'required':['wifi']}}).json()
            self.assertIn(LIVE['id'],[x['id'] for x in chat['results']])
        with patch.object(facts,'snapshot',AsyncMock(return_value=([],False))):
            self.assertFalse(client.post('/api/search',json={'mode':'live'}).json()['contributions_available'])
    def test_submission_and_review(self):
        client=TestClient(app)
        payload={'listing_id':LIVE['id'],'field':'wifi','value':True,'observed_on':TODAY.isoformat(),'evidence_type':'visit','evidence_note':'Checked Wi-Fi while touring property.'}
        identity=AsyncMock(return_value=('token',{'id':'11111111-1111-4111-8111-111111111111'}))
        with patch.object(accounts,'require_identity',identity),patch.object(moderation,'rpc',AsyncMock(return_value='id')) as rpc:
            response=client.post('/api/account/contributions/submit',json=payload)
            self.assertEqual(response.status_code,200);self.assertEqual(response.json()['status'],'pending');self.assertEqual(response.headers['cache-control'],'no-store')
            self.assertEqual(rpc.call_args.args[2]['p_value'],True)
            self.assertEqual(client.post('/api/account/contributions/submit',json={**payload,'value':'yes'}).status_code,400)
            self.assertEqual(client.post('/api/account/contributions/submit',json={**payload,'listing_id':'not-a-property'}).status_code,404)
            with patch.object(moderation,'is_moderator',AsyncMock(return_value=False)):
                self.assertEqual(client.post('/api/account/contributions/review',json={'id':'11111111-1111-4111-8111-111111111111','decision':'approve','note':'Checked the evidence'}).status_code,403)

class EntityTests(unittest.TestCase):
    def test_review_only_candidates(self):
        a={'id':'a','name':'Sri Lotus PG','coords':[17.44,78.38],'city':'Hyderabad','area':'Madhapur','source_kind':'osm'}
        b={**a,'id':'b','name':'Shree Lotus Paying Guest','coords':[17.4401,78.3801],'source_kind':'registry'}
        c={**b,'id':'c','coords':[17.5,78.5]}
        d={**b,'id':'d','name':'Victory Residency'}
        self.assertGreater(score_pair(a,b)['score'],.8)
        self.assertIsNone(score_pair(a,c));self.assertIsNone(score_pair(a,d))
        self.assertEqual(len(propose([a,b,c,d])),1)
        self.assertEqual(propose([a,b],excluded=[('b','a')]),[])
        self.assertEqual(a['name'],'Sri Lotus PG')
        x={**b,'coords':None};self.assertIsNone(score_pair(a,x)['distance_km'])
