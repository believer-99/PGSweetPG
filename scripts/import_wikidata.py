"""Fetch Wikidata metro coordinates (CC0), one bounded query per city, no personal data."""
import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine import CITIES

# Bounding boxes cover the city and surrounding metro catchment, not municipal boundaries.
BOXES={
    'Hyderabad':(78.20,17.20,78.70,17.65),
    'Bengaluru':(77.35,12.68,77.85,13.24),
    'Gurugram':(76.95,28.30,77.25,28.65),
    'Delhi':(76.82,28.32,77.55,28.96),
    'Pune':(73.58,18.35,74.03,18.78),
}
ENDPOINT='https://query.wikidata.org/sparql'
LIMIT=500

def query(city):
    x1,y1,x2,y2=BOXES[city]
    return f'''SELECT DISTINCT ?item ?itemLabel ?coord WHERE {{
      SERVICE wikibase:box {{ ?item wdt:P625 ?coord .
        bd:serviceParam wikibase:cornerWest "Point({x1} {y1})"^^geo:wktLiteral .
        bd:serviceParam wikibase:cornerEast "Point({x2} {y2})"^^geo:wktLiteral . }}
      ?item wdt:P31/wdt:P279* wd:Q928830 .
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
    }} LIMIT {LIMIT}'''

def convert(payload):
    out={}
    for b in payload['results']['bindings']:
        qid=b['item']['value'].rsplit('/',1)[-1]
        m=re.fullmatch(r'Point\((-?\d+(?:\.\d+)?) (-?\d+(?:\.\d+)?)\)',b['coord']['value'])
        if not m or not re.fullmatch(r'Q\d+',qid): continue
        lon,lat=map(float,m.groups())
        if not -90<=lat<=90 or not -180<=lon<=180: continue
        out[qid]={'id':qid,'name':b['itemLabel']['value'],'coords':[lat,lon]}
    return sorted(out.values(),key=lambda x:x['id'])

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--city',choices=list(CITIES),action='append')
    parser.add_argument('--output',type=Path,default=ROOT/'data/metro_wikidata.json')
    args=parser.parse_args()
    data=json.loads(args.output.read_text()) if args.output.exists() else {'license':'CC0','source':ENDPOINT,'cities':{}}
    for city in args.city or CITIES:
        req=urllib.request.Request(ENDPOINT+'?'+urllib.parse.urlencode({'query':query(city),'format':'json'}),headers={'User-Agent':'PGSweetPG/0.2 (Research; https://github.com/believer-99/PGSweetPG)','Accept':'application/sparql-results+json'})
        try:
            with urllib.request.urlopen(req,timeout=35) as r: raw=json.load(r)
            if len(raw['results']['bindings'])>=LIMIT: raise ValueError('Query hit limit; do not treat truncated result as complete')
            stations=convert(raw)
            if not stations: raise ValueError('No usable station records')
            data['cities'][city]={'fetched_at':datetime.now(timezone.utc).isoformat(),'stations':stations}
            args.output.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n')
            print(f'{city}: {len(stations)} station records',flush=True)
        except Exception as exc:
            print(f'{city}: import failed ({exc}); kept previous snapshot',file=sys.stderr,flush=True)
        time.sleep(2)
    print(f"Stored {sum(len(v['stations']) for v in data['cities'].values())} city-station rows",flush=True)

if __name__=='__main__':main()
