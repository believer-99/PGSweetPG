"""Supabase GoTrue authentication and RLS-scoped PostgREST.
No service-role key, no password storage, no application-issued JWTs.
The browser receives only HttpOnly, same-site session cookies.
"""
from datetime import UTC, datetime
import base64
import json
import os
import re
from typing import Literal
from urllib.parse import urlparse
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from engine import default_preferences, normalize_preferences, rank_listings
import sources

router=APIRouter(prefix='/api/account')
ACCESS='pgsweetpg_access'
REFRESH='pgsweetpg_refresh'
SITE='https://pgsweetpg.ash99.dev'

def settings():
    url=(os.getenv('SUPABASE_URL') or os.getenv('NEXT_PUBLIC_SUPABASE_URL') or '').rstrip('/')
    key=os.getenv('SUPABASE_PUBLISHABLE_KEY') or os.getenv('NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY') or os.getenv('SUPABASE_ANON_KEY') or os.getenv('NEXT_PUBLIC_SUPABASE_ANON_KEY') or ''
    if not url or not key: return None
    parsed=urlparse(url)
    if parsed.scheme!='https' or not parsed.hostname or not parsed.hostname.endswith('.supabase.co') or parsed.path or parsed.query or parsed.fragment or parsed.username: return None
    if not key.startswith('sb_publishable_'):
        # Legacy anon key is permitted, but never accept a service-role key.
        try:
            body=key.split('.')[1]; claims=json.loads(base64.urlsafe_b64decode(body+'='*(-len(body)%4)))
            if claims.get('role')!='anon': return None
        except Exception: return None
    return url,key

def enabled(): return settings() is not None

def secure(request): return bool(os.getenv('VERCEL') or os.getenv('VERCEL_ENV') or request.url.scheme=='https' or request.headers.get('x-forwarded-proto')=='https')

def csrf(request):
    if request.headers.get('x-pgsweetpg-account')!='1': raise HTTPException(403,'Missing account request header')
    origin=request.headers.get('origin')
    if origin and origin not in {SITE,str(request.base_url).rstrip('/')}: raise HTTPException(403,'Cross-origin account request blocked')
    if not enabled(): raise HTTPException(503,'Accounts are not configured yet')

def set_session(request,response,data):
    if not isinstance(data.get('access_token'),str) or not isinstance(data.get('refresh_token'),str):
        raise HTTPException(502,'Invalid session response')
    expires=max(30,min(int(data.get('expires_in',3600)),86400))
    for name,token,age in [(ACCESS,data['access_token'],expires),(REFRESH,data['refresh_token'],30*86400)]:
        response.set_cookie(name,token,max_age=age,httponly=True,secure=secure(request),samesite='lax',path='/')
    response.headers['Cache-Control']='no-store'

def clear_session(request,response):
    for name in (ACCESS,REFRESH):
        response.delete_cookie(name,path='/',httponly=True,secure=secure(request),samesite='lax')

async def remote(method,path,token=None,params=None,body=None,prefer=None):
    cfg=settings()
    if not cfg: raise HTTPException(503,'Accounts are not configured yet')
    url,key=cfg
    headers={'apikey':key,'Accept':'application/json'}
    if token: headers['Authorization']='Bearer '+token
    if prefer: headers['Prefer']=prefer
    try:
        async with httpx.AsyncClient(timeout=10,follow_redirects=False) as client:
            return await client.request(method,url+path,headers=headers,params=params,json=body)
    except httpx.RequestError:
        raise HTTPException(503,'Account service unavailable, try again')

async def identity(request,response):
    csrf(request)
    token=request.cookies.get(ACCESS)
    refresh=request.cookies.get(REFRESH)
    if token:
        r=await remote('GET','/auth/v1/user',token)
        if r.is_success:
            return token,validated_user(r.json())
        if r.status_code not in (400,401,403): raise HTTPException(503,'Account service unavailable')
    if refresh:
        r=await remote('POST','/auth/v1/token',params={'grant_type':'refresh_token'},body={'refresh_token':refresh})
        if r.is_success:
            session=r.json();set_session(request,response,session)
            token=session['access_token']
            user=await remote('GET','/auth/v1/user',token)
            if user.is_success: return token,validated_user(user.json())
        elif r.status_code not in (400,401,403): raise HTTPException(503,'Account service unavailable')
    clear_session(request,response)
    # No caller-provided ID or unverified token claims are trusted.
    return None,None

def validated_user(value):
    try:
        return {'id':str(UUID(value['id'])),'email':str(value.get('email') or '')}
    except (ValueError,KeyError,TypeError):
        raise HTTPException(502,'Invalid user response')

async def require_identity(request,response):
    token,user=await identity(request,response)
    if not user: raise HTTPException(401,'Sign in to use your account')
    return token,user

async def db(method,table,token,params=None,body=None,prefer=None):
    resp=await remote(method,'/rest/v1/'+table,token,params,body,prefer)
    if not resp.is_success:
        # Do not expose provider internals, SQL, credentials or user data.
        raise HTTPException(503,'Account database unavailable. Check the migration.')
    return resp.json() if resp.content else None

async def profile(token,user):
    await db('POST','pg_profiles',token,params={'on_conflict':'user_id'},body={'user_id':user['id']},prefer='resolution=ignore-duplicates,return=minimal')
    rows=await db('GET','pg_profiles',token,{'user_id':'eq.'+user['id'],'select':'display_name,preferences,mode,remember_history'})
    if not rows: raise HTTPException(503,'Profile not available')
    return rows[0]

async def state(token,user):
    pro=await profile(token,user)
    history=await db('GET','pg_search_history',token,{'user_id':'eq.'+user['id'],'select':'id,query,preferences,mode,source,view_limit,result_ids,result_count,created_at','order':'created_at.desc','limit':'50'})
    saved=await db('GET','pg_shortlist',token,{'user_id':'eq.'+user['id'],'select':'listing_id,mode,created_at','order':'created_at.desc','limit':'500'})
    from facts import listings as current_listings
    live,_=await current_listings('live')
    lookup={r['id']:(r,mode) for mode,rows in [('demo',sources.load('demo')),('live',live)] for r in rows}
    records=[]
    for item in saved:
        rid=item['listing_id']
        if rid in lookup:
            row,mode=lookup[rid]
            records.append({**item,'name':row['name'],'city':row['city'],'listing':rank_listings([row],default_preferences(row['city']))[0]})
        else: records.append({**item,'name':'Unavailable listing','city':None,'listing':None})
    return {'user':user,'profile':pro,'history':history,'saved':records}

class Credentials(BaseModel):
    email:str=Field(min_length=3,max_length=254)
    password:str=Field(min_length=8,max_length=256)

class ProfilePatch(BaseModel):
    display_name:str=Field(default='',max_length=80)
    preferences:dict|None=None
    mode:Literal['demo','live']='demo'
    remember_history:bool=False

class HistoryEntry(BaseModel):
    query:str=Field(min_length=1,max_length=1500)
    preferences:dict=Field(default_factory=dict)
    mode:Literal['demo','live']='demo'
    source:Literal['search','assistant']='search'
    view_limit:int|None=Field(default=None,ge=1,le=50)

class DeleteHistory(BaseModel):
    id:UUID|None=None

class SavedListing(BaseModel):
    listing_id:str=Field(min_length=1,max_length=128)
    mode:Literal['demo','live']
    saved:bool

@router.post('/signup')
async def signup(req:Credentials,request:Request,response:Response):
    csrf(request)
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',req.email): raise HTTPException(400,'Enter a valid email address')
    r=await remote('POST','/auth/v1/signup',params={'redirect_to':SITE},body={'email':req.email.strip(),'password':req.password})
    if not r.is_success: raise HTTPException(400,'Could not create account. Verify email setup or try again later.')
    data=r.json()
    if data.get('access_token'): set_session(request,response,data);return {'confirmation_required':False}
    return {'confirmation_required':True}

@router.post('/login')
async def login(req:Credentials,request:Request,response:Response):
    csrf(request)
    r=await remote('POST','/auth/v1/token',params={'grant_type':'password'},body={'email':req.email.strip(),'password':req.password})
    if not r.is_success: raise HTTPException(401,'Sign-in failed. Check your credentials or confirm your email.')
    set_session(request,response,r.json())
    return {'ok':True}

@router.post('/session')
async def session(request:Request,response:Response):
    token,user=await identity(request,response)
    return await state(token,user) if user else {'user':None}

@router.post('/logout')
async def logout(request:Request,response:Response):
    csrf(request)
    token=request.cookies.get(ACCESS)
    # Revoke the provider refresh session; always let the browser clear local cookies.
    revoked=False
    try:
        token,_=await identity(request,response)
        if token: revoked=(await remote('POST','/auth/v1/logout',token,params={'scope':'local'})).is_success
    except HTTPException: pass
    clear_session(request,response)
    return {'ok':True,'revoked':revoked}

@router.post('/profile')
async def update_profile(req:ProfilePatch,request:Request,response:Response):
    token,user=await require_identity(request,response)
    data={'user_id':user['id'],'display_name':req.display_name.strip(),'remember_history':req.remember_history,'updated_at':datetime.now(UTC).isoformat()}
    if req.preferences is not None: data.update(preferences=normalize_preferences(req.preferences),mode=req.mode)
    await db('POST','pg_profiles',token,{'on_conflict':'user_id'},data,'resolution=merge-duplicates,return=minimal')
    return {'profile':await profile(token,user)}

@router.post('/history')
async def write_history(req:HistoryEntry,request:Request,response:Response):
    token,user=await require_identity(request,response)
    if not req.query.strip(): raise HTTPException(400,'Query must not be empty')
    pro=await profile(token,user)
    if not pro['remember_history']: return {'saved':False}
    p=normalize_preferences(req.preferences)
    from facts import listings as current_listings
    data,_=await current_listings(req.mode)
    rows=rank_listings(data,p)
    shown=rows[:req.view_limit] if req.view_limit else rows
    await db('POST','pg_search_history',token,body={'user_id':user['id'],'query':req.query.strip(),'preferences':p,'mode':req.mode,'source':req.source,'view_limit':req.view_limit,'result_ids':[r['id'] for r in shown[:100]],'result_count':len(rows)},prefer='return=minimal')
    return {'saved':True}

@router.post('/history/delete')
async def delete_history(req:DeleteHistory,request:Request,response:Response):
    token,user=await require_identity(request,response)
    params={'user_id':'eq.'+user['id']}
    if req.id: params['id']='eq.'+str(req.id)
    await db('DELETE','pg_search_history',token,params,prefer='return=minimal')
    return {'ok':True}

@router.post('/shortlist')
async def save_listing(req:SavedListing,request:Request,response:Response):
    token,user=await require_identity(request,response)
    if req.saved:
        from facts import listings as current_listings
        data,_=await current_listings(req.mode)
        if not any(r['id']==req.listing_id for r in data): raise HTTPException(400,'Listing not found')
        await db('POST','pg_shortlist',token,{'on_conflict':'user_id,listing_id'},{'user_id':user['id'],'listing_id':req.listing_id,'mode':req.mode},'resolution=ignore-duplicates,return=minimal')
    else:
        await db('DELETE','pg_shortlist',token,{'user_id':'eq.'+user['id'],'listing_id':'eq.'+req.listing_id},prefer='return=minimal')
    return {'ok':True}
