"""Constrained, server-resolved assistant controls. No model-supplied listing IDs or coordinates."""
import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class MapAction(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    kind:Literal['limit','all','focus','detail','fit','office']
    number:int|None=Field(default=None,ge=1,le=50)

ORDINALS={'first':1,'second':2,'third':3,'fourth':4,'fifth':5,'best':1,'top':1}

def explicit_action(query):
    q=query.casefold()
    if re.search(r'\b(?:show|display|restore|see)\s+(?:me\s+)?(?:all|every)\s+(?:results|stays|pgs|properties|listings|matches)\b',q): return MapAction(kind='all')
    m=re.search(r'\b(?:top|first|only)\s+(\d{1,2})\b',q)
    if m and 1<=int(m[1])<=50: return MapAction(kind='limit',number=int(m[1]))
    if re.search(r'\b(?:zoom|center|centre|focus|pan)\b.*\b(?:office|workplace)\b',q): return MapAction(kind='office')
    if re.search(r'\b(?:fit|zoom out|show all)\b.*\b(?:map|results|pins|stays)\b|\bfit (?:the )?map\b',q): return MapAction(kind='fit')
    if re.search(r'\b(?:highlight|focus|zoom|show|select|open|details?|view|pin)\b',q):
        m=re.search(r'\b(?:result|listing|property|stay|pg|number|option)\s*#?\s*(\d{1,2})\b|#\s*(\d{1,2})\b',q)
        number=int(m[1] or m[2]) if m else next((v for k,v in ORDINALS.items() if re.search(r'\b'+k+r'\b',q)),None)
        if number and 1<=number<=50:
            kind='detail' if re.search(r'\b(?:open|details?)\b',q) else 'focus'
            return MapAction(kind=kind,number=number)
    return None

def explicit_sort(query):
    q=query.casefold()
    if re.search(r'\b(?:sort|order|rank)\b.*\b(?:rent|price|cheap|budget)\b|\bcheapest(?: first)?\b|\blowest (?:rent|price)\b',q): return 'rent'
    if re.search(r'\b(?:sort|order|rank)\b.*\b(?:distance|commute|nearest)\b|\bnearest (?:first|office)\b|\bclosest (?:first|to (?:the |my )?office)\b',q): return 'distance'
    if re.search(r'\b(?:sort|rank|order)\b.*\b(?:best match|personalized|personalised)\b',q): return 'match'
    if re.search(r'\b(?:sort|rank|order)\b.*\b(?:coverage|completeness)\b',q): return 'confidence'
    return None

def resolve_view(rows,p,view_limit,action):
    limit=view_limit
    if action and action.kind=='limit' and action.number: limit=action.number
    if action and action.kind=='all': limit=None
    shown=rows[:limit] if limit else rows
    view={'limit':limit,'total':len(rows),'shown':len(shown),'focus_id':None,'map_action':'fit','open_detail':False,'message':None}
    if action and action.kind in ('focus','detail'):
        rank=action.number
        if rank is None or rank>len(shown):
            view['message']='That result number is not in the current list.'
        else:
            r=shown[rank-1]
            view.update(focus_id=r['id'],map_action='focus' if r.get('coords') else 'fit',open_detail=action.kind=='detail',
                        message=f'Selected result {rank}: {r["name"]}.'+(' It has no confirmed map coordinates.' if not r.get('coords') else ''))
    elif action and action.kind=='office':
        if p.get('office'): view.update(map_action='office',message='Centered the map on your selected workplace.')
        else: view['message']='Select a workplace before centering the map on it.'
    elif action and action.kind=='limit':
        view['message']=f'Showing {len(shown)} of {len(rows)} matches in both the list and map.'
    elif action and action.kind=='all': view['message']=f'Restored all {len(rows)} matches.'
    elif action and action.kind=='fit': view['message']='Fitted the map to the visible mapped results and workplace.'
    return shown,view
