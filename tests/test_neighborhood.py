import unittest
from unittest.mock import patch
from scripts.import_neighborhood import convert
import sources

class NeighborhoodTests(unittest.TestCase):
    def test_only_allowed_public_poi(self):
        raw={'elements':[{'type':'node','id':1,'lat':17.447,'lon':78.376,'tags':{'name':'Test market','shop':'supermarket','phone':'not retained'}},
                         {'type':'node','id':2,'lat':17.447,'lon':78.376,'tags':{'name':'Private gym','leisure':'fitness_centre','access':'private'}},
                         {'type':'way','id':3,'center':{'lat':0,'lon':0},'tags':{'name':'Outside','leisure':'park'}}]}
        data=convert(raw,'Hyderabad')
        self.assertEqual(data['records'],[{'id':'node/1','n':'Test market','c':['grocery'],'p':[17.447,78.376]}])
    def test_join_and_coordinate_correction(self):
        row={'city':'Hyderabad','coords':[17.447,78.376],'nearby':{},'nearby_evidence':{}}
        snap={'hubs':[[17.447,78.376]],'records':[{'id':'node/1','n':'Test','c':['grocery'],'p':[17.448,78.376]}]}
        with patch.object(sources,'neighborhood',return_value=snap):
            enriched=sources.enrich_neighborhood(row)
            self.assertAlmostEqual(enriched['nearby']['grocery'],.111,places=2)
            self.assertEqual(enriched['nearby_evidence']['grocery']['source_url'],'https://www.openstreetmap.org/node/1')
            moved=sources.enrich_location({**enriched,'coords':[17.50,78.45]}, {})
            self.assertNotIn('grocery',moved['nearby'])
            self.assertNotIn('grocery',moved['nearby_evidence'])
    def test_committed_snapshot(self):
        summary=sources.summary()
        self.assertEqual(sum(summary['poi_city_rows'].values()),1870)
        self.assertGreater(summary['poi_enriched'],0)
        self.assertTrue(all(not r.get('nearby_evidence') for r in sources.load('live') if not r.get('coords')))
