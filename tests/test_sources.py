import unittest
import sources
from engine import default_preferences,rank_listings

class SourceTests(unittest.TestCase):
    def test_actual_snapshots(self):
        rows=sources.load('live'); stats=sources.summary()
        self.assertEqual(len(rows),582)
        self.assertEqual(stats['mapped_count'],282)
        self.assertEqual(stats['registry_count'],300)
        self.assertEqual(stats['metro_enriched'],282)
        self.assertEqual(sum(stats['metro_city_rows'].values()),609)
        self.assertTrue(all(r['rent'] is None and not r['is_demo'] for r in rows))
        self.assertTrue(all(r['coords'] is None for r in rows if r['source_kind']=='registry'))
        self.assertTrue(all(r['nearby']['metro']>=0 and r['nearby_evidence']['metro']['source_url'].startswith('https://www.wikidata.org/wiki/Q') for r in rows if r['source_kind']=='osm'))
    def test_obvious_non_accommodation_names_excluded(self):
        from source_quality import osm_candidate_name
        self.assertFalse(osm_candidate_name('PG Cricket Academy'))
        self.assertFalse(osm_candidate_name('Example PG Road'))
        self.assertTrue(osm_candidate_name('Example Ladies PG'))

    def test_archive_does_not_pass_unknown_hard_requirement(self):
        p={**default_preferences('Bengaluru'),'max_rent':10000}
        self.assertFalse(rank_listings(sources.load('live'),p))
        p['include_unknown']=True
        self.assertTrue(all('rent' in r['unknown_constraints'] for r in rank_listings(sources.load('live'),p)))
    def test_exact_corroboration_only(self):
        osm={'id':'osm-test','city':'Bengaluru','name':'TEST PG','area':'Whitefield','coords':[12.9,77.6]}
        a={'records':[{'id':'bbmp-test','name':'Test Pg','ward':'Whitefield','application_date':'2026-01-01'}]}
        rows,linked=sources.combine([osm],{},a)
        self.assertEqual(linked,1);self.assertEqual(len(rows),1);self.assertIn('registry_evidence',rows[0])
        a['records'][0]['ward']='Other ward'
        rows,linked=sources.combine([osm],{},a)
        self.assertEqual(linked,0);self.assertIsNone(rows[1]['coords'])
