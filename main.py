from pathlib import Path
import json, os
import llm
import sources
import accounts
import facts
import moderation
import owners
import asyncio
import personalization
from chat_actions import explicit_action,explicit_sort,resolve_view
from fastapi import FastAPI, HTTPException, Header, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from engine import CITIES,AMENITIES,NEARBY,FEATURES,default_preferences,normalize_preferences,extract_query,rank_listings,learn_weights,informative_pair,matches,pair_delta
ROOT=Path(__file__).resolve().parent
app=FastAPI(title='PGSweetPG',version='0.1.0')
app.include_router(accounts.router)
app.include_router(moderation.router)
app.include_router(owners.router)
app.include_router(personalization.router)

@app.exception_handler(RequestValidationError)
async def validation_error(request:Request,exc:RequestValidationError):
    if request.url.path.startswith('/api/account/'):
        return JSONResponse(status_code=422,content={'detail':'Invalid account request. Check the entered fields.'},headers={'Cache-Control':'no-store'})
    return await request_validation_exception_handler(request,exc)

@app.middleware('http')
async def account_no_cache(request,call_next):
    response=await call_next(request)
    if request.url.path.startswith('/api/account/'):
        response.headers['Cache-Control']='no-store'
    return response

app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')

def listings(mode):
    if mode not in ('demo','live'): raise HTTPException(400,'Unknown data mode')
    return sources.load(mode)

class Search(BaseModel):
    preferences:dict=Field(default_factory=dict)
    mode:str='demo'
class Parse(BaseModel):
    query:str=Field(min_length=1,max_length=1500)
    preferences:dict=Field(default_factory=dict)
class Feedback(Search):
    chosen_id:str=Field(max_length=128)
    rejected_id:str=Field(max_length=128)

class Compare(Search):
    seen:list[tuple[str,str]]=Field(default_factory=list,max_length=200)

@app.get('/')
def home(): return FileResponse(ROOT/'static/index.html')
@app.get('/api/health')
def health():
    return {'status':'ok','app':'PGSweetPG','version':app.version,'demo_count':len(listings('demo')),'live_count':len(listings('live')),'sources':sources.summary()}

@app.get('/api/config')
async def config():
    (approved,available),(owner_rows,owner_available),learning_available=await asyncio.gather(facts.snapshot(),owners.listings(),personalization.available())
    return {'cities':CITIES,'amenities':AMENITIES,'nearby':NEARBY,'features':FEATURES,'defaults':default_preferences(),'accounts_enabled':accounts.enabled(),'contributions_enabled':available,'owners_enabled':owner_available,'learning_enabled':learning_available,'owner_listing_count':len(owner_rows),'contribution_fields':facts.FIELD_LABELS,'llm_enabled':llm.enabled(),'llm_provider':llm.provider() if llm.enabled() else None,'llm_access_required':llm.access_required(),'map_tile_url':os.getenv('MAP_TILE_URL','https://tile.openstreetmap.org/{z}/{x}/{y}.png'),'map_attribution':os.getenv('MAP_TILE_ATTRIBUTION','© OpenStreetMap contributors'),'live_count':len(listings('live'))+len(owner_rows),'demo_count':len(listings('demo')),'sources':sources.summary()}

@app.post('/api/search')
async def search(req:Search):
    listings(req.mode)
    data,available=await facts.listings(req.mode)
    p=normalize_preferences(req.preferences)
    return {'preferences':p,'results':rank_listings(data,p),'contributions_available':available}

async def parse_preferences(query,p,code='',allow_actions=False):
    p=normalize_preferences(p); warning=None
    if llm.enabled() and llm.authorized(code):
        try:
            result=await llm.extract(query,p,code,allow_actions=allow_actions)
            if result is not None:
                updated,changed,provider=result[:3]
                return {'preferences':updated,'changed':changed,'parser':provider,'warning':None,'model_action':result[3] if allow_actions else None}
            warning='Assistant is busy; using local rules.'
        except Exception:
            warning='LLM unavailable or response invalid; using local rules.'
    elif llm.enabled() and llm.access_required():
        warning='Private AI access not unlocked; using local rules.'
    p,changed=extract_query(query,p)
    sort=explicit_sort(query)
    if sort and sort!=p['sort']: p['sort']=sort; changed.append('sort')
    return {'preferences':p,'changed':changed,'parser':'Local rules','warning':warning}

@app.post('/api/parse')
async def parse(req:Parse,x_ai_access_code:str=Header(default='',max_length=128)):
    return await parse_preferences(req.query,req.preferences,x_ai_access_code)

class Chat(Parse):
    mode:str='demo'
    view_limit:int|None=Field(default=None,ge=1,le=50)

def grounded_reply(rows,p,mode,changed):
    prefix='Demo results (fictional).' if mode=='demo' else 'Open-data prospects (historical or unverified).'
    lines=[prefix]
    if changed: lines.append('Updated: '+', '.join(changed)+'.')
    if not rows:
        lines.append('No matching records. Try relaxing a constraint or explicitly including unconfirmed requirements.')
    else:
        lines.append(f'{len(rows)} matching records in {p["city"]}.')
        for r in rows[:3]:
            rent='rent unknown' if r['rent'] is None else f'₹{r["rent"]:,.0f}/month'
            distance='distance unknown' if r['distance_km'] is None else f'{r["distance_km"]:.1f} km straight-line'
            lines.append(f'{r["name"]}: {rent}, {distance}, score {r["score"]:.0f}/100.')
        if any(r['unknown_constraints'] for r in rows[:3]):
            lines.append('Some requirements need confirmation.')
    if mode=='live': lines.append('Confirm current rent, availability and amenities directly with the property.')
    return '\n'.join(lines)

@app.post('/api/chat')
async def chat(req:Chat,x_ai_access_code:str=Header(default='',max_length=128)):
    listings(req.mode)
    data,available=await facts.listings(req.mode)
    parsed=await parse_preferences(req.query,req.preferences,x_ai_access_code,allow_actions=True)
    action=explicit_action(req.query) or parsed.pop('model_action',None)
    parsed.pop('model_action',None)
    sort=explicit_sort(req.query)
    if sort and sort!=parsed['preferences']['sort']:
        parsed['preferences']['sort']=sort
        parsed['changed'].append('sort')
    rows=rank_listings(data,parsed['preferences'])
    shown,view=resolve_view(rows,parsed['preferences'],req.view_limit,action)
    reply=grounded_reply(shown,parsed['preferences'],req.mode,parsed['changed'])
    if view['message']: reply+='\n'+view['message']
    return {**parsed,'reply':reply,'results':shown,'view':view,'contributions_available':available,
            'suggestions':['Show top 5','Highlight result 1','Fit the map','Show all results']}

@app.post('/api/compare')
async def compare(req:Compare):
    if any(len(i)>128 for pair in req.seen for i in pair): raise HTTPException(400,'Invalid listing ID')
    p=normalize_preferences(req.preferences)
    listings(req.mode)
    data,_=await facts.listings(req.mode)
    pair=informative_pair(data,p,req.seen)
    return {'pair':None if pair is None else list(pair[:2]),'information':None if pair is None else pair[2]}

@app.post('/api/feedback')
async def feedback(req:Feedback):
    listings(req.mode)
    data,_=await facts.listings(req.mode)
    p=normalize_preferences(req.preferences); byid={r['id']:r for r in data}
    a,b=byid.get(req.chosen_id),byid.get(req.rejected_id)
    if not a or not b or a['id']==b['id'] or a['city']!=p['city'] or b['city']!=p['city']: raise HTTPException(400,'Select two different listings in your city')
    if not matches(a,p)[0] or not matches(b,p)[0]: raise HTTPException(400,'Both properties must pass the current filters')
    d=pair_delta(p,a,b); informative=max(d.values())-min(d.values())>=1e-9
    return {'weights':learn_weights(p,a,b),'updated':informative,'message':'Weights updated from one explicit comparison.' if informative else 'No informative differences in known attributes; weights unchanged.'}
