"""Convert a licensed Overture Places GeoJSON export to separate PG prospects.
Run the official overturemaps CLI first (see docs/DATA_SOURCES.md). No scraped data.
"""
import argparse, json, math, re, sys
from datetime import datetime, UTC
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import CITIES
ROOT=Path(__file__).resolve().parents[1]
NAME=re.compile(r'\b(?:paying[ -]?guest|co[ -]?living|p\.?g\.?|working (?:women|men|professional)s? hostel)\b',re.I)
CLEAR=re.compile(r'\b(?:paying[ -]?guest|co[ -]?living|working (?:women|men|professional)s? hostel|(?:ladies|gents|girls|boys|women|men)\s+(?:pg|hostel)|pg\s+(?:hostel|accommodation|residence))\b',re.I)
LODGING=re.compile(r'hostel|accommodation|lodging|boarding|guest_house|hotel|residence|apartment',re.I)

def convert(payload,city,release):
    rows=[]
    if payload.get('type')!='FeatureCollection': raise ValueError('Expected a GeoJSON FeatureCollection')
    areas=list(CITIES[city]['areas'].values())
    bounds=(min(x[0] for x in areas)-.04,max(x[0] for x in areas)+.04,min(x[1] for x in areas)-.04,max(x[1] for x in areas)+.04)
    for feature in payload.get('features',[]):
        p=feature.get('properties') or {}
        geom=feature.get('geometry') or {}
        name=str((p.get('names') or {}).get('primary') or '').strip()
        uid=str(p.get('id') or feature.get('id') or '')
        cat=str(p.get('basic_category') or (p.get('categories') or {}).get('primary') or '')
        if not name or len(name)>180 or not re.fullmatch(r'[A-Za-z0-9_-]{8,128}',uid): continue
        if not NAME.search(name) or not (CLEAR.search(name) or LODGING.search(cat)): continue
        if p.get('operating_status') in ('permanently_closed','closed'): continue
        if geom.get('type')!='Point': continue
        try: lon,lat=map(float,geom['coordinates'][:2])
        except (TypeError,ValueError,KeyError): continue
        if not all(map(math.isfinite,(lat,lon))) or not(bounds[0]<=lat<=bounds[1] and bounds[2]<=lon<=bounds[3]): continue
        # No full personal addresses, phone, email, extracted ratings or claimed amenities.
        rows.append({'id':'overture-'+uid,'name':name,'city':city,'area':'Area not supplied','coords':[lat,lon],
                     'rent':None,'deposit':None,'room_type':None,'gender':None,'amenities':{},'nearby':{},
                     'source':'Overture Maps Places · CDLA-Permissive-2.0 / Apache-2.0','source_kind':'overture',
                     'source_url':'https://explore.overturemaps.org/','source_release':release,'source_id':uid,'source_category':cat,
                     'source_fetched_at':datetime.now(UTC).isoformat(),'is_demo':False,
                     'notes':'Licensed name/category-matched POI. Not a verified PG, vacancy, price or facility. Possible cross-source duplicates remain.'})
    return rows

def main():
    p=argparse.ArgumentParser();p.add_argument('geojson',type=Path);p.add_argument('--city',required=True,choices=list(CITIES));p.add_argument('--release',required=True)
    args=p.parse_args()
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}\.\d+',args.release):p.error('Provide the exact Overture release YYYY-MM-DD.N')
    rows=convert(json.loads(args.geojson.read_text()),args.city,args.release)
    path=ROOT/'data/overture.json'
    existing=json.loads(path.read_text()) if path.exists() else []
    merged={r['id']:r for r in existing};merged.update({r['id']:r for r in rows})
    path.write_text(json.dumps(list(merged.values()),indent=2,ensure_ascii=False)+'\n')
    print(f'Accepted {len(rows)} candidate rows; {len(merged)} total in separate Overture snapshot. Inspect before committing.')
if __name__=='__main__':main()
