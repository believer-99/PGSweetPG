import unittest
from scripts.import_overture import convert

def feature(id,name,category,coords=(78.36,17.44),closed=False):
    return {'type':'Feature','geometry':{'type':'Point','coordinates':list(coords)},'properties':{'id':id,'names':{'primary':name},'basic_category':category,'phones':['private'],'emails':['private'],'operating_status':'permanently_closed' if closed else 'open'}}
class OvertureTests(unittest.TestCase):
    def test_conservative_conversion(self):
        data={'type':'FeatureCollection','features':[feature('00000001','Test PG','hostel'),feature('00000002','PG Hospital','hospital'),feature('00000003','Test Co-living','lodging',coords=(0,0)),feature('00000004','Closed PG','lodging',closed=True)]}
        rows=convert(data,'Hyderabad','2026-12-16.0')
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['id'],'overture-00000001')
        self.assertIsNone(rows[0]['rent'])
        self.assertNotIn('phones',rows[0])
        self.assertEqual(rows[0]['source_release'],'2026-12-16.0')
