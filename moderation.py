"""Authenticated submission and moderation routes. Database RPCs recheck authorization."""
from datetime import date,timedelta,datetime
from zoneinfo import ZoneInfo
from typing import Literal,Any
from uuid import UUID
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
import accounts
import facts
import sources

router=APIRouter(prefix='/api/account/contributions')
COLUMNS='id,listing_id,field_key,value,observed_on,evidence_type,evidence_note,status,created_at,reviewed_at,review_note'

async def base_lookup():
    from owners import listings
    approved,_=await listings()
    return {r['id']:r for r in sources.load('live')+approved}

async def rpc(name,token,body):
    r=await accounts.remote('POST','/rest/v1/rpc/'+name,token,body=body)
    if not r.is_success:
        # Never surface raw provider SQL or sensitive evidence in errors.
        if r.status_code in (401,403): raise HTTPException(403,'Moderator permission or sign-in required')
        if r.status_code==409: raise HTTPException(409,'You already have a pending suggestion for this field')
        if r.status_code==400:
            try: code=r.json().get('code')
            except ValueError: code=None
            if code=='42501': raise HTTPException(403,'This review is not permitted; use a different moderator for your own suggestions')
            if code=='22023': raise HTTPException(400,'Invalid, already reviewed, newer observation exists, or contribution limit reached')
        raise HTTPException(503,'Contribution database unavailable. Check the migration.')
    return r.json() if r.content else None

async def is_moderator(token):
    return (await rpc('pg_is_moderator',token,{})) is True

async def require_moderator(request,response):
    token,user=await accounts.require_identity(request,response)
    if not await is_moderator(token): raise HTTPException(403,'Moderator access required')
    return token,user

class Submit(BaseModel):
    model_config=ConfigDict(extra='forbid')
    listing_id:str=Field(min_length=1,max_length=128)
    field:str=Field(min_length=1,max_length=40)
    value:Any
    observed_on:date
    evidence_type:Literal['resident','owner','visit','public_source']
    evidence_note:str=Field(min_length=10,max_length=1000)

class Review(BaseModel):
    model_config=ConfigDict(extra='forbid')
    id:UUID
    decision:Literal['approve','reject','revoke']
    note:str=Field(min_length=5,max_length=500)

class PairReview(BaseModel):
    model_config=ConfigDict(extra='forbid')
    left_id:str=Field(min_length=1,max_length=128)
    right_id:str=Field(min_length=1,max_length=128)
    decision:Literal['same','different']
    note:str=Field(min_length=5,max_length=500)

@router.post('/submit')
async def submit(req:Submit,request:Request,response:Response):
    token,user=await accounts.require_identity(request,response)
    row=(await base_lookup()).get(req.listing_id)
    if not row or row.get('is_demo'): raise HTTPException(404,'Select an existing open-data property')
    if req.field not in facts.FIELD_LABELS or not facts.valid_value(req.field,req.value,row['city']): raise HTTPException(400,'Invalid field value or property coordinates outside the supported city')
    today=datetime.now(ZoneInfo('Asia/Kolkata')).date()
    if not today-timedelta(days=730)<=req.observed_on<=today: raise HTTPException(400,'Observation must be within the past two years and not in the future')
    if len(req.evidence_note.strip())<10: raise HTTPException(400,'Provide meaningful evidence for the reviewer')
    value=[round(v,6) for v in req.value] if req.field=='coords' else int(req.value) if req.field in ('rent','deposit') else req.value
    rid=await rpc('pg_submit_contribution',token,{'p_listing_id':req.listing_id,'p_field':req.field,'p_value':value,
              'p_observed_on':req.observed_on.isoformat(),'p_evidence_type':req.evidence_type,'p_evidence_note':req.evidence_note.strip()})
    return {'id':rid,'status':'pending'}

async def describe(items):
    lookup=await base_lookup()
    return [{**item,'listing_name':lookup.get(item['listing_id'],{}).get('name','Unavailable prospect'),
             'city':lookup.get(item['listing_id'],{}).get('city','Unknown'),
             'current_base':(lookup.get(item['listing_id'],{}).get('amenities',{}).get(item['field_key'])
                             if item['field_key'] in facts.AMENITIES else lookup.get(item['listing_id'],{}).get(item['field_key']))}
            for item in items]

@router.post('/mine')
async def mine(request:Request,response:Response):
    token,user=await accounts.require_identity(request,response)
    items=await accounts.db('GET','pg_contributions',token,
        {'user_id':'eq.'+user['id'],'select':COLUMNS,'order':'created_at.desc','limit':'100'})
    return {'suggestions':await describe(items),'moderator':await is_moderator(token)}

@router.post('/queue')
async def queue(request:Request,response:Response):
    token,_=await require_moderator(request,response)
    items=await accounts.db('GET','pg_contributions',token,
        {'status':'eq.pending','select':COLUMNS,'order':'created_at.asc','limit':'100'})
    reviewed=await accounts.db('GET','pg_contributions',token,
        {'status':'in.(approved,rejected,revoked)','select':COLUMNS,'order':'reviewed_at.desc','limit':'50'})
    # Include the currently published fact (without identity) so reviewers can
    # spot conflict or stale observations against both base and published values.
    public,_=await facts.snapshot()
    index={(r['listing_id'],r['field_key']):r for r in public if isinstance(r,dict)}
    pending=await describe(items); history=await describe(reviewed)
    for item in pending+history:
        f=index.get((item['listing_id'],item['field_key']))
        item['current_public']=({k:f.get(k) for k in ('value','observed_on','approved_at')} if f else None)
    return {'pending':pending,'reviewed':history}

@router.post('/review')
async def review(req:Review,request:Request,response:Response):
    token,_=await require_moderator(request,response)
    if len(req.note.strip())<5: raise HTTPException(400,'Add a review reason')
    status=await rpc('pg_review_contribution',token,{'p_id':str(req.id),'p_decision':req.decision,'p_note':req.note.strip()})
    facts.invalidate()
    return {'status':status}

@router.post('/entity-candidates')
async def candidates(request:Request,response:Response):
    token,_=await require_moderator(request,response)
    from entity_resolution import propose
    rows,_=await facts.listings('live')
    reviews=await accounts.db('GET','pg_entity_reviews',token,{'select':'left_id,right_id,decision,review_note,reviewed_at','limit':'1000'})
    reviewed={(x['left_id'],x['right_id']) for x in reviews}
    pairs=propose(rows,limit=100,excluded=reviewed)
    return {'candidates':pairs,'reviewed':reviews[:50]}

@router.post('/entity-review')
async def entity_review(req:PairReview,request:Request,response:Response):
    token,_=await require_moderator(request,response)
    rows=await base_lookup()
    a,b=rows.get(req.left_id),rows.get(req.right_id)
    if not a or not b or a['id']==b['id'] or a['city']!=b['city']: raise HTTPException(400,'Select two distinct real records in the same city')
    if len(req.note.strip())<5: raise HTTPException(400,'Add a review reason')
    await rpc('pg_review_entity',token,{'p_left':a['id'],'p_right':b['id'],'p_decision':req.decision,'p_note':req.note.strip()})
    return {'decision':req.decision}
