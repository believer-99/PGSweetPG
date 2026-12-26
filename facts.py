"""Validated public field-level overlays; original licensed snapshots remain untouched."""
from datetime import date, datetime
from zoneinfo import ZoneInfo
import math
import time
import httpx
from engine import CITIES, AMENITIES
import sources
import accounts

FIELD_LABELS={'rent':'Monthly rent','deposit':'Security deposit','coords':'Property location',
              'room_type':'Room type','gender':'PG eligibility','availability':'Vacancy',
              **AMENITIES}
EVIDENCE_TYPES=('resident','owner','visit','public_source')
# Freshness is a conservative product policy, not a statistical confidence model.
EXPIRY={'rent':90,'deposit':90,'availability':14,'room_type':180,'gender':180,**{k:180 for k in AMENITIES}}
CACHE_SECONDS=20
_cache=None

def valid_value(field,value,city):
    if field in ('rent','deposit'):
        return (type(value) in (int,float) and (500 if field=='rent' else 0)<=value<=1000000
                and value==int(value))
    if field in AMENITIES or field=='availability': return type(value) is bool
    if field=='room_type': return value in ('single','double','triple','shared')
    if field=='gender': return value in ('men','women','unisex')
    if field=='coords':
        if city not in CITIES or not isinstance(value,list) or len(value)!=2: return False
        if not all(type(v) in (int,float) and -180<=v<=180 for v in value): return False
        return all(abs(v-c)<=.35 for v,c in zip(value,CITIES[city]['center']))
    return False

def invalidate(): 
    global _cache
    _cache=None

async def fetch_public(cfg):
    """Read only approved fields that have public column grants. Never use a secret key."""
    url,key=cfg
    fields='listing_id,field_key,value,observed_on,evidence_type,approved_at'
    found=[]
    async with httpx.AsyncClient(timeout=3,follow_redirects=False) as client:
        # Stable ordering and page size respect PostgREST's usual row limit.
        for offset in range(0,20000,500):
            r=await client.get(url+'/rest/v1/pg_listing_facts',headers={'apikey':key,'Accept':'application/json'},
                               params={'select':fields,'order':'listing_id.asc,field_key.asc','limit':'500','offset':str(offset)})
            r.raise_for_status()
            page=r.json()
            if not isinstance(page,list): raise ValueError('Invalid public fact response')
            found.extend(page)
            if len(page)<500: return found
        raise ValueError('Public fact pagination cap reached')

async def snapshot():
    global _cache
    cfg=accounts.settings()
    if not cfg: return [],False
    now=time.monotonic()
    if _cache and _cache[0]==cfg[0] and now<_cache[1]: return _cache[2],_cache[3]
    try:
        rows=await fetch_public(cfg);ok=True
    except (httpx.HTTPError,ValueError,TypeError):
        # Do not silently pretend an unavailable overlay is current.
        rows=[];ok=False
    _cache=(cfg[0],now+CACHE_SECONDS,rows,ok)
    return rows,ok

def apply(rows,public_facts,today=None):
    today=today or datetime.now(ZoneInfo('Asia/Kolkata')).date()
    byid={r['id']:r for r in rows if not r.get('is_demo')}
    grouped={}
    for fact in public_facts:
        if not isinstance(fact,dict): continue
        listing_id=fact.get('listing_id')
        if not isinstance(listing_id,str): continue
        row=byid.get(listing_id);k=fact.get('field_key');v=fact.get('value')
        if not row or not isinstance(k,str) or not valid_value(k,v,row['city']): continue
        if fact.get('evidence_type') not in EVIDENCE_TYPES: continue
        try:
            observed=date.fromisoformat(fact['observed_on'])
            approved=datetime.fromisoformat(fact['approved_at'].replace('Z','+00:00'))
            if observed>today or approved.tzinfo is None: continue
        except (ValueError,KeyError,TypeError,AttributeError): continue
        # A deterministic latest observation wins if the response contains duplicate entries.
        old=grouped.get(row['id'],{}).get(k)
        if old and (observed,approved)<old[0]: continue
        grouped.setdefault(row['id'],{})[k]=((observed,approved),v,fact['evidence_type'])
    result=[]
    metro=sources.read('metro_wikidata.json',{}) if any('coords' in g for g in grouped.values()) else None
    for r in rows:
        changes=grouped.get(r['id'])
        if not changes or r.get('is_demo'): result.append(r);continue
        current={**r,'amenities':dict(r.get('amenities',{})),'contribution_evidence':{}}
        for k,((observed,approved),v,kind) in changes.items():
            age=(today-observed).days
            stale=k in EXPIRY and age>EXPIRY[k]
            current['contribution_evidence'][k]={'value':v,'observed_on':observed.isoformat(),
                'approved_at':approved.isoformat(),'evidence_type':kind,'stale':stale,
                'label':'Admin-reviewed community report'}
            # A stale approved correction is shown in the evidence section but not used as
            # a current fact. It must not silently restore a conflicting older base value.
            if k in AMENITIES: current['amenities'][k]=None if stale else v
            else: current[k]=None if stale else v
        if 'coords' in changes and current.get('coords'): current=sources.enrich_location(current,metro or {})
        result.append(current)
    return result

async def listings(mode):
    rows=sources.load(mode)
    if mode=='demo': return rows,True
    from owners import listings as owner_listings
    import asyncio
    (approved,available),(owner_rows,_)=await asyncio.gather(snapshot(),owner_listings())
    return apply(rows+owner_rows,approved),available
