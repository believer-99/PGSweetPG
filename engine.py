"""Deterministic preference extraction and uncertainty-aware ranking."""
from __future__ import annotations
import math, re
from itertools import combinations
from typing import Any

CITIES = {
 'Hyderabad': {'center':[17.44,78.38], 'areas':{'Financial District':[17.418,78.342],'HITEC City':[17.447,78.376],'Gachibowli':[17.440,78.349],'Kondapur':[17.464,78.357],'Madhapur':[17.448,78.391]}},
 'Bengaluru': {'center':[12.94,77.65], 'areas':{'Electronic City':[12.845,77.661],'Whitefield':[12.970,77.749],'Koramangala':[12.935,77.625],'Bellandur':[12.928,77.675],'Manyata Tech Park':[13.046,77.621]}},
 'Gurugram': {'center':[28.46,77.07], 'areas':{'Cyber City':[28.495,77.088],'Golf Course Road':[28.451,77.105],'Udyog Vihar':[28.510,77.079],'Sector 44':[28.451,77.075],'Sohna Road':[28.418,77.039]}},
 'Delhi': {'center':[28.62,77.21], 'areas':{'Connaught Place':[28.632,77.219],'Nehru Place':[28.549,77.254],'Saket':[28.524,77.207],'Dwarka':[28.592,77.046],'Laxmi Nagar':[28.630,77.278]}},
 'Pune': {'center':[18.55,73.83], 'areas':{'Hinjawadi':[18.591,73.738],'Kharadi':[18.551,73.951],'Magarpatta':[18.516,73.929],'Baner':[18.560,73.788],'Viman Nagar':[18.567,73.914]}}
}
ALIASES={'bangalore':'Bengaluru','bengaluru':'Bengaluru','gurgaon':'Gurugram','gurugram':'Gurugram','new delhi':'Delhi','delhi':'Delhi','pune':'Pune','hyderabad':'Hyderabad'}
AMENITIES={'wifi':'Wi-Fi','ac':'AC','food':'Meals','laundry':'Laundry','gym':'Gym','attached_bath':'Attached bath','power_backup':'Power backup','housekeeping':'Housekeeping','parking':'Parking','flexible_curfew':'Flexible curfew','workspace':'Work desk','kitchen':'Kitchen access'}
NEARBY={'metro':'Metro','mall':'Mall','gym':'Gym','cafes':'Cafés','clubs':'Clubs','grocery':'Grocery','park':'Park'}
FEATURES=('rent','distance','amenities','lifestyle','confidence')
DEFAULT_WEIGHTS={'rent':35,'distance':35,'amenities':15,'lifestyle':10,'confidence':5}

def default_preferences(city='Hyderabad'):
    return {'city':city,'office':None,'office_label':'','max_rent':None,'max_distance':None,'room_type':None,'gender':None,'required':[], 'preferred':[], 'nearby':[], 'weights':dict(DEFAULT_WEIGHTS),'include_unknown':False,'sort':'match'}

def bounded(v, lo, hi):
    try: return max(lo,min(hi,float(v))) if math.isfinite(float(v)) else None
    except (ValueError,TypeError,OverflowError): return None

def normalize_preferences(raw, base=None):
    p=default_preferences(); p.update(base or {}); raw=raw if isinstance(raw,dict) else {}
    if isinstance(raw.get('city'),str) and raw['city'] in CITIES: p['city']=raw['city']
    for k in ('office_label',):
        if k in raw: p[k]=str(raw[k] or '')[:100]
    if 'office' in raw:
        o=raw['office']; p['office']=None
        if isinstance(o,(tuple,list)) and len(o)==2 and (lat:=bounded(o[0],-90,90)) is not None and (lon:=bounded(o[1],-180,180)) is not None: p['office']=[lat,lon]
    for k,hi in [('max_rent',1000000),('max_distance',200)]:
        if k in raw: p[k]=bounded(raw[k],0,hi)
    for k,allowed in [('room_type',('single','double','triple','shared')),('gender',('men','women','unisex'))]:
        if k in raw: p[k]=raw[k] if raw[k] in allowed else None
    for k,allowed in [('required',AMENITIES),('preferred',AMENITIES),('nearby',NEARBY)]:
        if k in raw and isinstance(raw[k],list): p[k]=list(dict.fromkeys(x for x in raw[k] if isinstance(x,str) and x in allowed))
    p['preferred']=[x for x in p['preferred'] if x not in p['required']]
    if isinstance(raw.get('weights'),dict):
        p['weights']={k:bounded(raw['weights'].get(k,p['weights'][k]),0,100) or 0 for k in FEATURES}
    if 'include_unknown' in raw: p['include_unknown']=raw['include_unknown'] is True
    if raw.get('sort') in ('match','rent','distance','confidence'): p['sort']=raw['sort']
    return p

def extract_query(query, base=None):
    """Conservative offline parser. Explicit hard limits only; no invented rent."""
    p=normalize_preferences(base or {}); q=query.lower().replace('wi-fi','wifi').replace('wi fi','wifi'); changed=[]
    for alias,city in sorted(ALIASES.items(),key=lambda x:-len(x[0])):
        if re.search(r'\b'+alias+r'\b',q):
            if city!=p['city']: p.update(city=city,office=None,office_label='')
            changed.append('city'); break
    for label,coord in CITIES[p['city']]['areas'].items():
        if label.lower() in q:
            p.update(office=coord,office_label=label); changed.append('office'); break
    m=re.search(r'(?:under|below|up to|within|max(?:imum)?|budget(?: of| is)?|less than|not more than)\s*(?:₹|rs\.?\s*|inr\s*)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k|thousand)?(?!\w)',q)
    if m and not re.match(r'\s*(?:km|kilomet|minutes|min\b)',q[m.end():]):
        val=float(m[1].replace(',',''))*(1000 if m[2] else 1)
        if 500<=val<=1000000: p['max_rent']=val; changed.append('rent')
    m=re.search(r'(\d+(?:\.\d+)?)\s*(?:km|kilometers?|kilometres?)\b',q)
    if m and re.search(r'within|under|below|at most|max',q): p['max_distance']=float(m[1]); changed.append('distance')
    for word in ('single','double','triple','shared'):
        if re.search(r'\b'+word+r'\s*(?:room|sharing|occupancy|bed)|\b'+word+r'\s*(?:,|$)',q): p['room_type']=word; changed.append('room type'); break
    if re.search(r'\b(?:girls|women|female|ladies)\s*(?:pg|only|hostel)',q): p['gender']='women'; changed.append('eligibility')
    elif re.search(r'\b(?:boys|men|male|gents)\s*(?:pg|only|hostel)',q): p['gender']='men'; changed.append('eligibility')
    elif re.search(r'\b(?:co-ed|coed|unisex)\b',q): p['gender']='unisex'; changed.append('eligibility')
    patterns={'wifi':r'\bwifi\b|\binternet\b','ac':r'\bac\b|air condition','food':r'\bfood\b|\bmeals?\b','laundry':r'\blaundry\b','gym':r'\bgym\b','attached_bath':r'attached (?:bath|washroom|toilet)','power_backup':r'power backup','housekeeping':r'housekeeping|cleaning service','parking':r'parking','flexible_curfew':r'no (?:strict )?curfew|flexible curfew|late[- ]night entry','workspace':r'work desk|study desk|workstation','kitchen':r'kitchen access|cook(?:ing)? facility'}
    for key,pat in patterns.items():
        hit=re.search(pat,q)
        if not hit: continue
        before=q[max(0,hit.start()-25):hit.start()]
        if re.search(r'(?:no need for|don.t care about|without|not needed|not required|no)\s*$',before):
            p['required']=[x for x in p['required'] if x!=key]; p['preferred']=[x for x in p['preferred'] if x!=key]; continue
        if key=='gym' and re.search(r'near(?:by)?\s+(?:a\s+)?gym',q): continue
        if re.search(r'(?:must have|need|require|essential|with)\s*(?:[\w -]+?\s+)?$',before) or key=='flexible_curfew':
            if key not in p['required']: p['required'].append(key)
        elif key not in p['preferred'] and key not in p['required']: p['preferred'].append(key)
        changed.append(AMENITIES[key])
    for key,pat in {'metro':'metro','mall':'mall','gym':'gym','cafes':'caf[eé]','clubs':'club','grocery':'grocer|supermarket','park':'park'}.items():
        if re.search(r'\b'+pat+r'[s]?\b',q) and (key!='gym' or re.search(r'near|close',q)):
            if key not in p['nearby']: p['nearby'].append(key)
            changed.append(NEARBY[key])
    for key,pat in [('rent',r'cheap|affordab|rent matters|budget first'),('distance',r'commute|close to (?:my )?office|near (?:my )?office|distance'),('amenities',r'amenities|facilities'),('lifestyle',r'nightlife|nearby|lifestyle'),('confidence',r'verified|reliab')]:
        if re.search(pat,q) and re.search(r'priorit|important|prefer|matters|first|most|cheap',q): p['weights'][key]=min(100,p['weights'][key]+20); changed.append(key+' priority')
    return normalize_preferences(p),list(dict.fromkeys(changed))

def haversine(a,b):
    if not a or not b: return None
    lat1,lon1,lat2,lon2=map(math.radians,[*a,*b]); dlat=lat2-lat1; dlon=lon2-lon1
    v=math.sin(dlat/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
    return 6371*2*math.asin(math.sqrt(min(1,max(0,v))))

def clamp(x): return max(0,min(1,x))
def matches(pg,p):
    unknown=[]; unmet=[]
    if pg['city']!=p['city']: return False,[]
    rent=pg.get('rent'); distance=haversine(p['office'],pg.get('coords'))
    for label,limit,value in [('rent',p['max_rent'],rent),('distance',p['max_distance'],distance)]:
        if limit is not None:
            if value is None: unknown.append(label)
            elif value>limit: unmet.append(label)
    for k in ('room_type','gender'):
        val=p[k]; actual=pg.get(k)
        if val:
            if not actual: unknown.append(k)
            elif actual!=val and not(k=='gender' and actual=='unisex' and val!='unisex') and not(k=='room_type' and val=='shared' and actual in ('double','triple')): unmet.append(k)
    for k in p['required']:
        state=pg.get('amenities',{}).get(k)
        if state is None: unknown.append(AMENITIES[k])
        elif state is not True: unmet.append(AMENITIES[k])
    return not unmet and (not unknown or p['include_unknown']),unknown

def features(pg,p):
    distance=haversine(p['office'],pg.get('coords')); rent=pg.get('rent')
    vals={'rent':None if rent is None else 1/(1+rent/(p['max_rent'] or 12000)), 'distance':None if distance is None else math.exp(-distance/(p['max_distance'] or 5))}
    desired=list(dict.fromkeys(p['required']+p['preferred'])); amenities=pg.get('amenities',{})
    if desired and any(amenities.get(k) is not None for k in desired): vals['amenities']=sum(1 if amenities.get(k) is True else 0 if amenities.get(k) is False else .35 for k in desired)/len(desired)
    else: vals['amenities']=None
    if p['nearby']:
        pois=pg.get('nearby',{}); vals['lifestyle']=sum(math.exp(-pois[k]/1.5) if isinstance(pois.get(k),(int,float)) else .35 for k in p['nearby'])/len(p['nearby']) if any(pois.get(k) is not None for k in p['nearby']) else None
    else: vals['lifestyle']=None
    # Coverage is not a verification claim. Real confidence estimates require calibration.
    relevant=[rent,pg.get('room_type'),pg.get('gender')]+[amenities.get(k) for k in desired]+[pg.get('nearby',{}).get(k) for k in p['nearby']]
    vals['confidence']=sum(x is not None for x in relevant)/len(relevant)
    return vals,distance

def active_features(p):
    return [k for k in FEATURES if k not in ('amenities','lifestyle','distance')
            or (k=='amenities' and (p['required'] or p['preferred']))
            or (k=='lifestyle' and p['nearby']) or (k=='distance' and p['office'])]

def normalized_weights(p):
    active=active_features(p)
    total=sum(p['weights'][k] for k in active)
    return {k:p['weights'][k]/total if total else 1/len(active) for k in active}

def missing_fraction(pg,p,v,k):
    if k=='amenities':
        desired=list(dict.fromkeys(p['required']+p['preferred']))
        return sum(pg.get('amenities',{}).get(x) is None for x in desired)/len(desired)
    if k=='lifestyle':
        return sum(pg.get('nearby',{}).get(x) is None for x in p['nearby'])/len(p['nearby'])
    return float(v[k] is None)

def rank_listings(listings,p):
    results=[]
    w=normalized_weights(p)
    for pg in listings:
        ok,unknown=matches(pg,p)
        if not ok: continue
        v,distance=features(pg,p)
        parts={k:w[k]*(v[k] if v[k] is not None else .35) for k in w}
        utility=sum(parts.values())
        uncertainty=sum(w[k]*missing_fraction(pg,p,v,k) for k in w)
        score=clamp(utility-.15*uncertainty-.08*len(unknown))
        reasons=[]
        if distance is not None: reasons.append(f'{distance:.1f} km from selected office (straight line)')
        if pg.get('rent') is not None and p['max_rent'] is not None: reasons.append(f'₹{p["max_rent"]-pg["rent"]:,.0f} under budget')
        if not unknown and p['required']: reasons.append('Meets listed required amenities')
        if unknown: reasons.append('Needs confirmation: '+', '.join(unknown))
        results.append({**pg,'distance_km':None if distance is None else round(distance,2),'score':round(score*100,1),'features':v,'unknown_constraints':unknown,'reasons':reasons,'coverage':round(v['confidence']*100),'contributions':{k:round(x*100,2) for k,x in parts.items()},'uncertainty_penalty':round(15*uncertainty,2),'constraint_penalty':8*len(unknown)})
    def key(r):
        if p['sort']=='match': return (-r['score'],r['id'])
        if p['sort']=='confidence': return (-r['coverage'],-r['score'],r['id'])
        field={'rent':'rent','distance':'distance_km'}[p['sort']]; return (r[field] is None,r[field] if r[field] is not None else math.inf,-r['score'],r['id'])
    return sorted(results,key=key)

PAIR_TEMPERATURE=5.0

def pair_delta(p,a,b):
    """Only jointly observed attributes provide a learning signal."""
    av,_=features(a,p); bv,_=features(b,p)
    diff={}
    for k in active_features(p):
        if k=='amenities':
            desired=list(dict.fromkeys(p['required']+p['preferred']))
            x,y=a.get('amenities',{}),b.get('amenities',{})
            diff[k]=sum(int(x[t])-int(y[t]) for t in desired if x.get(t) is not None and y.get(t) is not None)/len(desired)
        elif k=='lifestyle':
            x,y=a.get('nearby',{}),b.get('nearby',{})
            diff[k]=sum(math.exp(-x[t]/1.5)-math.exp(-y[t]/1.5) for t in p['nearby'] if x.get(t) is not None and y.get(t) is not None)/len(p['nearby'])
        else:
            diff[k]=av[k]-bv[k] if av[k] is not None and bv[k] is not None else 0.0
    return diff

def pair_probability(w,d):
    return 1/(1+math.exp(-PAIR_TEMPERATURE*sum(w[k]*d[k] for k in w)))

def project_simplex(v):
    """Euclidean projection onto nonnegative weights summing to one."""
    ordered=sorted(v.values(),reverse=True); cumulative=0; theta=0
    for i,x in enumerate(ordered,1):
        cumulative+=x
        if x>(cumulative-1)/i: theta=(cumulative-1)/i
    return {k:max(0,x-theta) for k,x in v.items()}

def learn_weights(p,chosen,rejected,lr=.35):
    """Projected gradient on pairwise logistic loss; no training on imputed values."""
    w=normalized_weights(p); d=pair_delta(p,chosen,rejected)
    if max(d.values())-min(d.values())<1e-9: return dict(p['weights'])
    prob=pair_probability(w,d)
    new=project_simplex({k:w[k]+lr*PAIR_TEMPERATURE*(1-prob)*d[k] for k in w})
    # Keep inactive priorities intact relative to the total active mass.
    active_mass=sum(p['weights'][k] for k in w)
    combined={k:(new[k]*(active_mass or 100) if k in new else p['weights'][k]) for k in FEATURES}
    total=sum(combined.values())
    return {k:round(100*combined[k]/total,2) for k in FEATURES}

def pair_key(a,b): return tuple(sorted((a,b)))

def informative_pair(listings,p,excluded=(),pool_size=50):
    """Greedy trace-Fisher criterion on eligible top-ranked candidates.
    Center the feature difference on the simplex tangent space; differences
    constant across all active dimensions cannot identify relative weights.
    """
    eligible=rank_listings(listings,{**p,'sort':'match'})[:pool_size]
    blocked={pair_key(*pair) for pair in excluded}
    w=normalized_weights(p); best=None; best_value=1e-12
    for a,b in combinations(eligible,2):
        if pair_key(a['id'],b['id']) in blocked: continue
        d=pair_delta(p,a,b); prob=pair_probability(w,d)
        mean=sum(d.values())/len(d)
        value=prob*(1-prob)*sum((x-mean)**2 for x in d.values())*PAIR_TEMPERATURE**2
        if value>best_value:
            best=(a['id'],b['id'],round(value,6)); best_value=value
    return best
