"""One-shot, opt-in OSM import. Records remain unconfirmed prospects, not verified PGs.
Data © OpenStreetMap contributors (ODbL). No personal phone numbers or photos imported.
"""
import argparse, json, sys, time, urllib.parse, urllib.request
from datetime import datetime,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import CITIES
ROOT=Path(__file__).resolve().parents[1]

def convert(payload, city):
    result=[]
    for e in payload.get('elements',[]):
        tags=e.get('tags',{}); center=e.get('center',e); lat,lon=center.get('lat'),center.get('lon'); name=tags.get('name','').strip()
        if not name or lat is None or lon is None: continue
        uid=f'osm-{e["type"]}-{e["id"]}'; area=tags.get('addr:suburb') or tags.get('addr:neighbourhood') or tags.get('addr:street') or 'Area not supplied'
        wifi=tags.get('internet_access')=='wlan' if tags.get('internet_access') in ('wlan','no') else None
        result.append({'id':uid,'name':name,'city':city,'area':area,'coords':[lat,lon],'rent':None,'room_type':None,'gender':None,'amenities':{'wifi':wifi},'nearby':{},'deposit':None,'source':'OpenStreetMap · ODbL','source_url':f'https://www.openstreetmap.org/{e["type"]}/{e["id"]}','source_fetched_at':datetime.now(timezone.utc).isoformat(),'osm_data_timestamp':payload.get('osm3s',{}).get('timestamp_osm_base'),'is_demo':False,'notes':'Name-matched OpenStreetMap prospect only. Verify it is a PG, and confirm availability, price and facilities directly.'})
    return result

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--city',choices=list(CITIES),action='append'); parser.add_argument('--endpoint',default='https://overpass-api.de/api/interpreter'); parser.add_argument('--contact',default='',help='Your project contact address for the User-Agent'); parser.add_argument('--from-json',type=Path,help='Previously downloaded Overpass JSON (requires one city)'); parser.add_argument('--hub-only',action='store_true',help='Only search around the first job hub in each city'); args=parser.parse_args()
    if args.from_json and (not args.city or len(args.city)!=1): parser.error('--from-json requires exactly one --city')
    path=ROOT/'data/osm.json'; existing=json.loads(path.read_text()) if path.exists() else []; imported={x['id']:x for x in existing}
    for city in args.city or CITIES:
        if args.from_json: payload=json.loads(args.from_json.read_text())
        else:
            coords=list(CITIES[city]['areas'].values()); coords=coords[:1] if args.hub_only else coords
            filters=''.join(f'nwr["name"~"(^|[^A-Za-z])PG([^A-Za-z]|$)|paying guest|co.?living|working (women|men|professionals).*hostel",i](around:{2000 if args.hub_only else 3000},{lat},{lon});' for lat,lon in coords)
            query=f'[out:json][timeout:25];({filters});out center tags;'
            agent='PGSweetPG/0.1 (local research prototype'+('; '+args.contact if args.contact else '')+')'
            req=urllib.request.Request(args.endpoint+'?'+urllib.parse.urlencode({'data':query}),headers={'User-Agent':agent,'Accept':'application/json'})
            try:
                with urllib.request.urlopen(req,timeout=35) as resp: payload=json.load(resp)
            except Exception as exc:
                print(f'{city}: import failed: {exc}',file=sys.stderr,flush=True); continue
        parsed=convert(payload,city)
        imported.update({x['id']:x for x in parsed}); path.write_text(json.dumps(list(imported.values()),indent=2,ensure_ascii=False)); print(f'{city}: {len(parsed)} candidates',flush=True)
        if not args.from_json: time.sleep(3)
    print(f'Total stored: {len(imported)}. © OpenStreetMap contributors, https://www.openstreetmap.org/copyright',flush=True)
if __name__=='__main__': main()
