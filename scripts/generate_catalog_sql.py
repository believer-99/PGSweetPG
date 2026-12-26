"""Generate a trusted catalog upsert for the moderation schema from live snapshots."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import sources

def quote(s):return "'"+str(s).replace("'","''")+"'"

def generate(rows):
    return ('-- Generated from committed licensed snapshots; catalog contains IDs and cities only.\n'
            'insert into public.pg_listing_catalog(listing_id,city) values\n'+
            ',\n'.join('('+quote(r['id'])+','+quote(r['city'])+')' for r in sorted(rows,key=lambda r:r['id']))+
            '\non conflict(listing_id) do update set city=excluded.city;\n')

if __name__=='__main__':
    print(generate(sources.load('live')),end='')
