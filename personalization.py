"""Private per-user pairwise preference learning with pre-update evaluation.
Demo and real comparisons are isolated; never train a shared model on user events.
"""
from typing import Literal
from uuid import uuid4,UUID
import time
import httpx
from pydantic import BaseModel,ConfigDict,Field,StrictBool
from fastapi import APIRouter,HTTPException,Request,Response
import accounts,facts,moderation
from engine import CITIES,DEFAULT_WEIGHTS,normalize_preferences,normalized_weights,pair_delta,learn_weights,matches
router=APIRouter(prefix='/api/account/learning')
_cache=None
class Consent(BaseModel):
    model_config=ConfigDict(extra='forbid')
    enabled:StrictBool
class Feedback(BaseModel):
    model_config=ConfigDict(extra='forbid')
    event_id:UUID=Field(default_factory=uuid4)
    preferences:dict=Field(default_factory=dict)
    mode:Literal['demo','live']='demo'
    chosen_id:str=Field(min_length=1,max_length=128)
    rejected_id:str=Field(min_length=1,max_length=128)

async def available():
    global _cache
    cfg=accounts.settings()
    if not cfg:return False
    now=time.monotonic()
    if _cache and _cache[0]==cfg[0] and now<_cache[1]:return _cache[2]
    try:
        async with httpx.AsyncClient(timeout=3,follow_redirects=False) as client:
            r=await client.post(cfg[0]+'/rest/v1/rpc/pg_learning_available',headers={'apikey':cfg[1]},json={})
            ok=r.is_success and r.json() is True
    except (httpx.HTTPError,ValueError):ok=False
    _cache=(cfg[0],now+20,ok);return ok

async def enabled(token,user):
    rows=await accounts.db('GET','pg_learning_settings',token,{'user_id':'eq.'+user['id'],'select':'enabled'})
    return bool(rows and rows[0]['enabled'])

def prediction(p,delta):
    weights=normalized_weights(p)
    margin=sum(weights[k]*delta[k] for k in weights)
    # Ties excluded from accuracy; not arbitrary wins.
    return None if abs(margin)<1e-9 else margin>0

def choice_update(p,a,b):
    d=pair_delta(p,a,b)
    informative=max(d.values())-min(d.values())>=1e-9
    return {'weights':learn_weights(p,a,b),'updated':informative,'delta':{k:round(v,8) for k,v in d.items()},
            'static_correct':prediction({**p,'weights':DEFAULT_WEIGHTS},d),'personalized_correct':prediction(p,d)}

def summarize_events(events):
    result={}
    for e in events:
        key=(e['city'],e['mode']);g=result.setdefault(key,{'comparisons':0,'static_decisions':0,'static_correct':0,'personalized_decisions':0,'personalized_correct':0})
        g['comparisons']+=1
        for k in ('static','personalized'):
            val=e.get(k+'_correct')
            if type(val) is bool:g[k+'_decisions']+=1;g[k+'_correct']+=int(val)
    for g in result.values():
        for k in ('static','personalized'):
            g[k+'_accuracy']=round(g[k+'_correct']/g[k+'_decisions'],4) if g[k+'_decisions'] else None
    return result

@router.post('/state')
async def state(request:Request,response:Response):
    token,user=await accounts.require_identity(request,response)
    consent=await enabled(token,user)
    if not consent:return {'enabled':False,'models':[]}
    models=await accounts.db('GET','pg_learning_models',token,{'user_id':'eq.'+user['id'],'select':'city,mode,weights,revision,updated_at','limit':'10'})
    events=await accounts.db('GET','pg_learning_events',token,{'user_id':'eq.'+user['id'],'select':'city,mode,static_correct,personalized_correct','limit':'1000'})
    stats=summarize_events(events)
    return {'enabled':True,'models':[{**m,'metrics':stats.get((m['city'],m['mode']),{})} for m in models]}

@router.post('/consent')
async def consent(req:Consent,request:Request,response:Response):
    token,_=await accounts.require_identity(request,response)
    await moderation.rpc('pg_set_learning_consent',token,{'p_enabled':req.enabled})
    return {'enabled':req.enabled}

@router.post('/reset')
async def reset(request:Request,response:Response):
    token,_=await accounts.require_identity(request,response)
    await moderation.rpc('pg_reset_learning',token,{})
    return {'reset':True}

@router.post('/feedback')
async def feedback(req:Feedback,request:Request,response:Response):
    token,user=await accounts.require_identity(request,response)
    if not await enabled(token,user):raise HTTPException(403,'Opt in to save learned priorities')
    p=normalize_preferences(req.preferences)
    data,_=await facts.listings(req.mode);byid={r['id']:r for r in data}
    a,b=byid.get(req.chosen_id),byid.get(req.rejected_id)
    if not a or not b or a['id']==b['id'] or not matches(a,p)[0] or not matches(b,p)[0]:raise HTTPException(400,'Both properties must pass current filters')
    model=await accounts.db('GET','pg_learning_models',token,{'user_id':'eq.'+user['id'],'city':'eq.'+p['city'],'mode':'eq.'+req.mode,'select':'weights,revision'})
    existing=await accounts.db('GET','pg_learning_events',token,{'user_id':'eq.'+user['id'],'event_id':'eq.'+str(req.event_id),'select':'event_id'})
    if existing and model:return {'weights':model[0]['weights'],'updated':True,'stored':True,'message':'Comparison already saved'}
    learned=choice_update(p,a,b)
    if not learned['updated']:return {'weights':learned['weights'],'updated':False,'stored':False,'message':'No informative differences in jointly observed features'}
    await moderation.rpc('pg_save_learning_event',token,{'p_event_id':str(req.event_id),'p_city':p['city'],'p_mode':req.mode,'p_chosen':a['id'],'p_rejected':b['id'],'p_delta':learned['delta'],'p_weights':learned['weights'],'p_revision':model[0]['revision'] if model else 0,'p_static_correct':learned['static_correct'],'p_personalized_correct':learned['personalized_correct']})
    return {'weights':learned['weights'],'updated':True,'stored':True,'message':'Priorities learned and saved privately'}
