"""Bounded, opt-in OSM neighborhood snapshots, not venue availability or completeness.
Run with --from-dir to convert authorized raw Overpass exports without network requests.
"""
import argparse,json,sys,time,urllib.request,urllib.parse
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from engine import CITIES,haversine
SELECTORS=['[shop=mall]','[leisure=fitness_centre]','[amenity=cafe]','[amenity=nightclub]','[shop~"^(supermarket|convenience)$"]','[leisure=park]']
RADIUS=2.5

def categories(t):
    return [k for k,b in [('mall',t.get('shop')=='mall'),('gym',t.get('leisure')=='fitness_centre'),('cafes',t.get('amenity')=='cafe'),('clubs',t.get('amenity')=='nightclub'),('grocery',t.get('shop') in ('supermarket','convenience')),('park',t.get('leisure')=='park')] if b]

def convert(payload,city):
    if payload.get('remark'):raise ValueError('Incomplete Overpass result')
    byid={}
    for e in payload.get('elements',[]):
        t=e.get('tags',{}); name=t.get('name','').strip(); coord=e.get('center',e)
        if not isinstance(name,str) or not name or len(name)>160 or e.get('type') not in ('node','way','relation'):continue
        if type(e.get('id')) is not int or e['id']<=0:continue
        if any(x in t for x in ['disused','abandoned','demolished','was:amenity']) or t.get('access') in ('no','private'):continue
        lat,lon=coord.get('lat'),coord.get('lon')
        if type(lat) not in (float,int) or type(lon) not in (float,int) or not -90<=lat<=90 or not -180<=lon<=180:continue
        # Polygon centers may be a little outside the actual search circle.
        if min(haversine([lat,lon],hub) for hub in CITIES[city]['areas'].values())>RADIUS+1:continue
        cats=categories(t)
        if not cats:continue
        uid=f"{e['type']}/{e['id']}"
        byid[uid]={'id':uid,'n':name,'c':cats,'p':[round(lat,6),round(lon,6)]}
    return {'city':city,'source':'OpenStreetMap via Overpass · ODbL','fetched_at':datetime.now(timezone.utc).isoformat(),'osm_data_timestamp':payload.get('osm3s',{}).get('timestamp_osm_base'),'radius_km':RADIUS,'hubs':list(CITIES[city]['areas'].values()),'records':sorted(byid.values(),key=lambda r:r['id'])}

def file_name(city):return 'poi_osm_'+city.lower()+'.json'

def main():
    p=argparse.ArgumentParser();p.add_argument('--city',choices=list(CITIES),action='append');p.add_argument('--from-dir',type=Path);args=p.parse_args()
    for city in args.city or CITIES:
        if args.from_dir:payload=json.loads((args.from_dir/(city+'.json')).read_text())
        else:
            query='[out:json][timeout:25];('+''.join(f'nwr["name"]{s}(around:{int(RADIUS*1000)},{lat},{lon});' for lat,lon in CITIES[city]['areas'].values() for s in SELECTORS)+');out center tags;'
            req=urllib.request.Request('https://overpass-api.de/api/interpreter?'+urllib.parse.urlencode({'data':query}),headers={'User-Agent':'PGSweetPG/0.3 (research prototype; https://pgsweetpg.ash99.dev)','Accept':'application/json'})
            try:
                with urllib.request.urlopen(req,timeout=35) as r:payload=json.load(r)
            except Exception as e:print(city, 'import failed:',e,flush=True);continue
        try: data=convert(payload,city)
        except ValueError as e:print(city,e,flush=True);continue
        (ROOT/'data'/file_name(city)).write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n')
        print(city,len(payload.get('elements',[])),'raw /',len(data['records']),'accepted',flush=True)
        if not args.from_dir:time.sleep(4)
if __name__=='__main__':main()
