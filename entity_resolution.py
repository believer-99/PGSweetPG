"""Review-only, interpretable PG entity-resolution candidates.

The score is a heuristic, not calibrated match probability. No record merging,
identity inference from missing geographic data, or cross-source field copying.
"""
from collections import defaultdict, Counter
from difflib import SequenceMatcher
from itertools import combinations
import math,re,unicodedata
from engine import haversine

GENERIC={'pg','paying','guest','guests','hostel','hostels','coliving','accommodation','stay','stays',
         'gents','mens','men','ladies','women','womens','girls','boys','for','the','and','luxury','deluxe','premium'}

def text(s):
    s=unicodedata.normalize('NFKD',str(s or '')).casefold()
    s=''.join(c for c in s if not unicodedata.combining(c))
    s=re.sub(r'\bp[.\s-]*g\b','pg',s)
    s=re.sub(r'\bco[ -]?living\b','coliving',s)
    s=re.sub(r'\b(?:shree|sree|shri)\b','sri',s)
    return ' '.join(re.findall(r'\w+',s))

def prepare(row):
    tokens=[w for w in text(row['name']).split() if w not in GENERIC]
    normalized=' '.join(sorted(tokens))
    grams=Counter(normalized[i:i+3] for i in range(max(0,len(normalized)-2)))
    return normalized,set(tokens),grams

def similarities(a,b):
    x,xt,xg=a;y,yt,yg=b
    if len(x)<3 or len(y)<3:return 0,0,0,0
    seq=SequenceMatcher(None,x,y,autojunk=False).ratio()
    overlap=len(xt&yt)/len(xt|yt) if xt|yt else 0
    den=math.sqrt(sum(v*v for v in xg.values())*sum(v*v for v in yg.values()))
    chars=sum(xg[k]*yg.get(k,0) for k in xg)/den if den else 0
    name=.55*seq+.25*chars+.20*overlap
    return name,seq,chars,overlap

def score_pair(a,b,pa=None,pb=None):
    if a['id']==b['id'] or a['city']!=b['city']:return None
    name,seq,chars,token=similarities(pa or prepare(a),pb or prepare(b))
    distance=haversine(a.get('coords'),b.get('coords'))
    aa=text(a.get('area'));bb=text(b.get('area'))
    locality=bool(aa and bb and aa==bb and aa!='area not supplied')
    # Distinct branches with the same brand and distant coordinates are not candidates.
    if distance is not None and distance>1.0:return None
    if distance is None and name<.82:return None
    if distance is not None and name<.65:return None
    geo=math.exp(-distance/.25) if distance is not None else 0
    score=.65*name+.25*geo+.10*float(locality)
    if score<.53:return None
    return {'score':round(score,3),'name_similarity':round(name,3),'sequence_similarity':round(seq,3),
            'char_trigram_similarity':round(chars,3),'token_jaccard':round(token,3),
            'distance_km':None if distance is None else round(distance,3),'locality_match':locality,
            'evidence':('Coordinates corroborate' if distance is not None and distance<=.25 else
                        'Nearby but location must be checked' if distance is not None else
                        'Location missing; identity cannot be established from name alone')}

def summarize(r):
    return {k:r.get(k) for k in ('id','name','city','area','coords','source_kind')}

def propose(rows,limit=100,excluded=()):
    """Block by city and shared lexical tokens/trigrams; score unique candidates."""
    items=sorted((r for r in rows if not r.get('is_demo')),key=lambda r:r['id'])
    prepared=[prepare(r) for r in items]
    index=defaultdict(list)
    for i,(r,(word,tokens,grams)) in enumerate(zip(items,prepared)):
        if len(word)<3:continue
        for key in {*(('token',t) for t in tokens),*(('gram',t) for t in grams)}:
            index[(r['city'],key)].append(i)
    pairs=set()
    for bucket in index.values():
        for i,j in combinations(bucket,2):pairs.add((i,j))
    denied={tuple(sorted(pair)) for pair in excluded}
    results=[]
    for i,j in sorted(pairs):
        a,b=items[i],items[j]
        if (a['id'],b['id']) in denied:continue
        features=score_pair(a,b,prepared[i],prepared[j])
        if features:
            results.append({'left':summarize(a),'right':summarize(b),**features})
    return sorted(results,key=lambda r:(-r['score'],r['left']['id'],r['right']['id']))[:limit]
