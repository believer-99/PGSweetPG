"""Self-attested owner intake, independent review and public offer snapshot."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from typing import Literal
from uuid import UUID
import time
import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt
import accounts, facts, moderation, sources
from engine import CITIES
router=APIRouter(prefix='/api/account/owners')
_cache=None
FIELDS='id,data,observed_on,evidence_note,status,created_at,reviewed_at,review_note'
class Register(BaseModel):
    model_config=ConfigDict(extra='forbid')
    business_name:str=Field(min_length=2,max_length=100)
    attested:StrictBool
class Offer(BaseModel):
    model_config=ConfigDict(extra='forbid')
    name:str=Field(min_length=2,max_length=100)
    city:Literal['Hyderabad','Bengaluru','Gurugram','Delhi','Pune']
    area:str=Field(min_length=2,max_length=100)
    coords:list[float]=Field(min_length=2,max_length=2)
    rent:StrictInt=Field(ge=500,le=1000000)
    deposit:StrictInt|None=Field(default=None,ge=0,le=1000000)
    room_type:Literal['single','double','triple','shared']
    gender:Literal['men','women','unisex']
    amenities:dict[str,StrictBool]=Field(default_factory=dict,max_length=12)
    availability:StrictBool|None=None
class Submit(BaseModel):
    model_config=ConfigDict(extra='forbid')
    offer:Offer
    observed_on:date
    evidence_note:str=Field(min_length=10,max_length=1000)
    publish_consent:StrictBool
class Withdraw(BaseModel):
    model_config=ConfigDict(extra='forbid')
    id:UUID

def clean(data):
    if not isinstance(data,dict): raise ValueError('Invalid offer')
    offer=Offer.model_validate(data)
    d=offer.model_dump(exclude_none=True)
    d['name']=d['name'].strip();d['area']=d['area'].strip()
    if min(len(d['name']),len(d['area']))<2 or not facts.valid_value('coords',d['coords'],d['city']) or any(k not in facts.AMENITIES for k in d['amenities']): raise ValueError('Invalid name, coordinates or amenity')
    d['coords']=[round(v,6) for v in d['coords']]
    return d

def today(): return datetime.now(ZoneInfo('Asia/Kolkata')).date()
def invalidate():
    global _cache
    _cache=None

async def snapshot():
    global _cache
    cfg=accounts.settings()
    if not cfg:return [],False
    now=time.monotonic()
    if _cache and _cache[0]==cfg[0] and now<_cache[1]:return _cache[2],_cache[3]
    rows=[];ok=False
    try:
        async with httpx.AsyncClient(timeout=3,follow_redirects=False) as client:
            for offset in range(0,10000,500):
                r=await client.get(cfg[0]+'/rest/v1/pg_owner_listings',headers={'apikey':cfg[1],'Accept':'application/json'},params={'select':'listing_id,data,observed_on,approved_at','order':'listing_id.asc','limit':'500','offset':str(offset)})
                r.raise_for_status();page=r.json()
                if not isinstance(page,list):raise ValueError('Invalid public response')
                rows.extend(page)
                if len(page)<500:ok=True;break
    except (httpx.HTTPError,ValueError,TypeError): pass
    if not ok:rows=[]
    _cache=(cfg[0],now+20,rows,ok)
    return rows,ok

def normalize(public,today_date=None):
    if not isinstance(public,dict):return None
    try:
        lid=public['listing_id']; uid=UUID(lid.removeprefix('owner-'))
        if lid!='owner-'+str(uid):return None
        d=clean(public['data']); observed=date.fromisoformat(public['observed_on']); approved=datetime.fromisoformat(public['approved_at'].replace('Z','+00:00'))
        age=((today_date or today())-observed).days
        if age<0 or approved.tzinfo is None:return None
    except (ValueError,KeyError,TypeError,AttributeError):return None
    row={**d,'id':lid,'source':'Admin-reviewed owner submission','source_kind':'owner','is_demo':False,'nearby':{},'notes':'Self-attested owner offer reviewed by a moderator; not a verified business registration or guarantee of availability. Rent is per person per month for the stated room type. Confirm details directly.','owner_evidence':{'observed_on':observed.isoformat(),'approved_at':approved.isoformat()},'deposit':d.get('deposit'),'availability':d.get('availability')}
    row['amenities']=dict(d['amenities'])
    row['owner_evidence']['stale_fields']=[]
    for k,value in list(d.items())+list(d['amenities'].items()):
        if k not in facts.EXPIRY or age<=facts.EXPIRY[k]:continue
        if k in facts.AMENITIES:row['amenities'][k]=None
        else:row[k]=None
        row['owner_evidence']['stale_fields'].append(k)
    return row

async def listings():
    records,ok=await snapshot();metro=sources.read('metro_wikidata.json',{})
    return [sources.enrich_location(row,metro) for r in records if (row:=normalize(r))],ok

@router.post('/register')
async def register(req:Register,request:Request,response:Response):
    token,_=await accounts.require_identity(request,response)
    if not req.attested or len(req.business_name.strip())<2:raise HTTPException(400,'Confirm you are authorized to list this business')
    await moderation.rpc('pg_register_owner',token,{'p_business_name':req.business_name.strip(),'p_attested':True})
    return {'registered':True}

@router.post('/mine')
async def mine(request:Request,response:Response):
    token,user=await accounts.require_identity(request,response)
    profiles=await accounts.db('GET','pg_owner_profiles',token,{'user_id':'eq.'+user['id'],'select':'business_name,registered_at'})
    items=await accounts.db('GET','pg_owner_submissions',token,{'user_id':'eq.'+user['id'],'select':FIELDS,'order':'created_at.desc','limit':'100'})
    return {'owner':profiles[0] if profiles else None,'submissions':items,'moderator':await moderation.is_moderator(token)}

@router.post('/submit')
async def submit(req:Submit,request:Request,response:Response):
    token,_=await accounts.require_identity(request,response)
    try:d=clean(req.offer.model_dump(exclude_none=True))
    except ValueError:raise HTTPException(400,'Invalid offer or coordinates outside supported city')
    if not req.publish_consent or not today()-timedelta(days=30)<=req.observed_on<=today() or len(req.evidence_note.strip())<10:raise HTTPException(400,'Consent, recent observation date and evidence are required')
    rid=await moderation.rpc('pg_submit_owner_listing',token,{'p_data':d,'p_observed_on':req.observed_on.isoformat(),'p_evidence_note':req.evidence_note.strip(),'p_publish_consent':True})
    return {'id':rid,'status':'pending'}

@router.post('/queue')
async def queue(request:Request,response:Response):
    token,_=await moderation.require_moderator(request,response)
    pending=await accounts.db('GET','pg_owner_submissions',token,{'status':'eq.pending','select':FIELDS,'order':'created_at.asc','limit':'100'})
    reviewed=await accounts.db('GET','pg_owner_submissions',token,{'status':'in.(approved,rejected,revoked,withdrawn)','select':FIELDS,'order':'created_at.desc','limit':'50'})
    return {'pending':pending,'reviewed':reviewed}

@router.post('/review')
async def review(req:moderation.Review,request:Request,response:Response):
    token,_=await moderation.require_moderator(request,response)
    status=await moderation.rpc('pg_review_owner_listing',token,{'p_id':str(req.id),'p_decision':req.decision,'p_note':req.note.strip()})
    invalidate();return {'status':status}

@router.post('/withdraw')
async def withdraw(req:Withdraw,request:Request,response:Response):
    token,_=await accounts.require_identity(request,response)
    status=await moderation.rpc('pg_withdraw_owner_listing',token,{'p_id':str(req.id)})
    invalidate();return {'status':status}
