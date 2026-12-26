"""Build a small, historical Bengaluru PG prospect snapshot from an ODbL archive.
Use a downloaded CSV.gz from https://github.com/Vonter/bbmp-trade-license.
Never import applicant names, personal contacts, exact addresses, or payment amounts.
"""
import argparse
import csv
import gzip
import hashlib
import json
import re
import unicodedata
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SOURCE='https://github.com/Vonter/bbmp-trade-license'
CATEGORY='paying guests accomodation and the like'
PG_NAME=re.compile(r'\b(?:p\.?\s*g\.?|paying\s+guest|hostel|co[ -]?living)\b',re.I)

def canonical(s):
    return ' '.join(re.findall(r'\w+',unicodedata.normalize('NFKC',s).casefold()))

def eligible(name,ward):
    return bool(name and ward and len(name)<=100 and len(ward)<=80 and
                PG_NAME.search(name) and not re.search(r'@|https?://|\d{6,}',name) and
                not re.search(r'@|https?://|\d{6,}',ward))

def build(path, limit=300, year='2026'):
    groups={}; pg_applications=0; recent=0; rejected=0
    with gzip.open(path,'rt',encoding='utf-8-sig',newline='') as stream:
        for row in csv.DictReader(stream):
            if not row['Sub Trade'].casefold().startswith(CATEGORY): continue
            pg_applications+=1
            date=row['Date'][:10]
            if not date.startswith(year+'-'): continue
            recent+=1
            name=' '.join(row['Trade Name'].split()); ward=' '.join(row['Ward'].split())
            if not eligible(name,ward):
                rejected+=1;continue
            key=(canonical(name),canonical(ward))
            candidate=(date,name,ward)
            if key not in groups or candidate>groups[key]: groups[key]=candidate
    records=[]
    # Most recent 300 distinct normalized name+ward pairs; ties fixed lexicographically.
    for date,name,ward in sorted(groups.values(),reverse=True)[:limit]:
        uid=hashlib.sha256((canonical(name)+'|'+canonical(ward)).encode()).hexdigest()[:18]
        records.append({'id':'bbmp-'+uid,'name':name,'ward':ward,'application_date':date})
    metadata={'source':SOURCE,'license':'ODbL-1.0','year':year,'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
              'pg_application_rows':pg_applications,'year_application_rows':recent,'year_rejected_name_or_ward':rejected,
              'distinct_name_ward_pairs':len(groups),'published_count':len(records),'selection':'Latest application per normalized business name + ward; newest first; limited sample; explicit PG/hostel/co-living business name required.'}
    return {'metadata':metadata,'records':records}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('archive',type=Path)
    p.add_argument('--limit',type=int,default=300)
    p.add_argument('--year',default='2026')
    p.add_argument('--output',type=Path,default=ROOT/'data/registry_bengaluru.json')
    args=p.parse_args()
    if not 1<=args.limit<=1000: p.error('limit must be 1..1000')
    out=build(args.archive,args.limit,args.year)
    args.output.write_text(json.dumps(out,ensure_ascii=False,separators=(',',':'))+'\n')
    print(json.dumps(out['metadata'],indent=2))

if __name__=='__main__':main()
