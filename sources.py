"""Source-aware runtime join: preserve original OSM, Wikidata and BBMP snapshots."""
from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata

from engine import haversine
from source_quality import osm_candidate_name

ROOT=Path(__file__).resolve().parent/'data'

def read(name,default):
    path=ROOT/name
    return json.loads(path.read_text()) if path.exists() else default

def canonical(s):
    return ' '.join(re.findall(r'\w+',unicodedata.normalize('NFKC',s or '').casefold()))

def enrich_metro(row,metro):
    if not row.get('coords'): return row
    # Delhi/Gurugram catchments overlap; de-duplicate Wikidata identifiers.
    cities=[row['city']]
    if row['city'] in ('Delhi','Gurugram'): cities=['Delhi','Gurugram']
    available={}
    for city in cities:
        snapshot=metro.get('cities',{}).get(city,{})
        for station in snapshot.get('stations',[]):
            available[station['id']] = (station,snapshot.get('fetched_at'))
    if not available: return row
    nearest,fetched=min(available.values(),key=lambda item:(haversine(row['coords'],item[0]['coords']),item[0]['id']))
    dist=round(haversine(row['coords'],nearest['coords']),3)
    return {**row,'nearby':{**row.get('nearby',{}),'metro':dist},
            'nearby_evidence':{**row.get('nearby_evidence',{}),'metro':{'name':nearest['name'],'source':'Wikidata · CC0',
                'source_url':'https://www.wikidata.org/wiki/'+nearest['id'],'fetched_at':fetched,
                'method':'Nearest among retrieved metro coordinates; straight-line distance. Operational status unverified.'}}}

@lru_cache(maxsize=8)
def neighborhood(city):
    return read('poi_osm_'+city.lower()+'.json',{})

def enrich_neighborhood(row):
    """Join nearest *retrieved* public POI by category in a bounded snapshot.
    Missing POIs mean unknown, not absence; use only near sampled hubs.
    """
    coords=row.get('coords')
    if not coords:return row
    names=['Delhi','Gurugram'] if row['city'] in ('Delhi','Gurugram') else [row['city']]
    nearest={}
    seen=set()
    for city in names:
        snapshot=neighborhood(city)
        hubs=snapshot.get('hubs',[])
        if not hubs or min(haversine(coords,h) for h in hubs)>2.0:continue
        for point in snapshot.get('records',[]):
            if point['id'] in seen:continue
            seen.add(point['id'])
            dist=haversine(coords,point['p'])
            if dist>2.5:continue
            for cat in point['c']:
                old=nearest.get(cat)
                if old is None or (dist,point['id'])<(old[0],old[1]['id']):
                    nearest[cat]=(dist,point,snapshot.get('osm_data_timestamp'))
    if not nearest:return row
    return {**row,'nearby':{**row.get('nearby',{}),**{k:round(v[0],3) for k,v in nearest.items()}},
            'nearby_evidence':{**row.get('nearby_evidence',{}),**{k:{'name':v[1]['n'],'source':'OpenStreetMap · ODbL',
              'source_url':'https://www.openstreetmap.org/'+v[1]['id'],'fetched_at':v[2],
              'method':'Nearest retrieved named POI within 2.5 km; straight-line, coverage and status unverified.'} for k,v in nearest.items()}}}

def enrich_location(row,metro):
    # A corrected position must not retain the previous coordinate-derived evidence.
    previous=row.get('nearby_evidence',{})
    row={**row,'nearby':{k:v for k,v in row.get('nearby',{}).items() if k not in previous},'nearby_evidence':{}}
    return enrich_neighborhood(enrich_metro(row,metro))

def registry_record(row):
    return {'id':row['id'],'name':row['name'],'city':'Bengaluru','area':row['ward'],'coords':None,
            'rent':None,'deposit':None,'room_type':None,'gender':None,'amenities':{},'nearby':{},
            'source':'BBMP trade-license archive · ODbL','source_kind':'registry',
            'source_url':'https://github.com/Vonter/bbmp-trade-license',
            'application_date':row['application_date'],'is_demo':False,
            'notes':'Historical PG-category trade application; not proof of current license, venue, availability, price or facilities. Ward only; no map pin.'}

def combine(osm,metro,archive):
    """Require exact normalized business name AND corroborating locality for auto-link.
    Unknown or differing localities are never geo-filled using another record.
    """
    rows=[enrich_metro({**row,'source_kind':'osm'},metro) for row in osm]
    keys={}
    for i,row in enumerate(rows):
        if row['city']!='Bengaluru' or row['area']=='Area not supplied': continue
        key=(canonical(row['name']),canonical(row['area']))
        keys.setdefault(key,[]).append(i)
    linked=0
    for raw in archive.get('records',[]):
        record=registry_record(raw)
        key=(canonical(record['name']),canonical(record['area']))
        candidates=keys.get(key,[])
        if len(candidates)==1:
            i=candidates[0]
            # A conservative candidate link, not proof of identity or verification.
            rows[i]={**rows[i],'registry_evidence':{'source':record['source'],'source_url':record['source_url'],
                      'application_date':record['application_date'],'ward':record['area'],
                      'method':'Exact normalized name and locality candidate link; independently unverified.'}}
            linked+=1
        else:
            rows.append(record)
    return rows,linked

@lru_cache(maxsize=2)
def load(mode):
    if mode=='demo': return read('demo.json',[])
    if mode=='live':
        metro=read('metro_wikidata.json',{})
        osm={r['id']:r for r in read('osm.json',[])+read('osm_extended.json',[]) if osm_candidate_name(r.get('name'))}
        rows=combine(list(osm.values()),metro,read('registry_bengaluru.json',{}))[0]
        # Keep independently licensed sources as separate snapshots. An identical
        # name alone is insufficient evidence that two listings are one business.
        return [enrich_neighborhood(r) for r in rows+[enrich_metro(r,metro) for r in read('overture.json',[])]]
    raise ValueError('Unsupported mode')

@lru_cache(maxsize=1)
def summary():
    rows=load('live')
    a=read('registry_bengaluru.json',{})
    metro=read('metro_wikidata.json',{}).get('cities',{})
    return {'osm_count':sum(r['source_kind']=='osm' for r in rows),
            'overture_count':sum(r['source_kind']=='overture' for r in rows),
            'registry_count':sum(r['source_kind']=='registry' for r in rows),
            'registry_imported':len(a.get('records',[])),
            'candidate_links':sum('registry_evidence' in r for r in rows),
            'mapped_count':sum(bool(r['coords']) for r in rows),
            'metro_enriched':sum('metro' in r.get('nearby_evidence',{}) for r in rows),
            'metro_city_rows':{city:len(v['stations']) for city,v in metro.items()},
            'poi_city_rows':{city:len(neighborhood(city).get('records',[])) for city in metro},
            'poi_enriched':sum(any(k!='metro' for k in r.get('nearby_evidence',{})) for r in rows)}
