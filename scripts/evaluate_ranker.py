"""Reproducible simulation, not an evaluation on real people or verified PGs."""
from pathlib import Path
import json, math, random, statistics, sys
from itertools import combinations
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine import (CITIES, FEATURES, normalize_preferences, features,
                    rank_listings, learn_weights, informative_pair, pair_key)

SEED=20261227
PROFILES=100
INTERACTIONS=8

def ndcg(ids,truth,k=5):
    def dcg(order): return sum(truth[x]/math.log2(i+2) for i,x in enumerate(order[:k]))
    ideal=sorted(truth,key=truth.get,reverse=True)
    return dcg(ids)/dcg(ideal) if dcg(ideal) else 0

def evaluate():
    rng=random.Random(SEED)
    data=json.loads((ROOT/'data/demo.json').read_text())
    metrics={m:[] for m in ('rent_only','distance_only','static_weights','random_feedback','active_feedback')}
    for i in range(PROFILES):
        city=list(CITIES)[i%len(CITIES)]
        p=normalize_preferences({'city':city,'office':rng.choice(list(CITIES[city]['areas'].values())),
                                 'preferred':['wifi','ac','food','laundry'], 'nearby':['metro','mall']})
        rows=[r for r in data if r['city']==city]
        ids=[r['id'] for r in rows]; byid={r['id']:r for r in rows}
        latent=[rng.gammavariate(.65,1) for _ in FEATURES]
        latent=[x/sum(latent) for x in latent]
        truth={}
        for r in rows:
            f,_=features(r,p)
            truth[r['id']]=sum(w*(f[k] if f[k] is not None else .35) for k,w in zip(FEATURES,latent))
        pairs=list(combinations(ids,2)); rng.shuffle(pairs)
        holdout=pairs[:30]; train=pairs[30:]
        def measure(method,prefs):
            ranked=rank_listings(rows,prefs); order=[r['id'] for r in ranked]; pos={x:i for i,x in enumerate(order)}
            tested=[(a,b) for a,b in holdout if abs(truth[a]-truth[b])>1e-9]
            accuracy=sum((pos[a]<pos[b])==(truth[a]>truth[b]) for a,b in tested)/len(tested)
            metrics[method].append((ndcg(order,truth),accuracy))
        def learn(method):
            current=p; seen=[]
            for step in range(INTERACTIONS):
                if method=='random_feedback':
                    available=[pair for pair in train if pair_key(*pair) not in seen]
                    a,b=rng.choice(available)
                else:
                    pair=informative_pair(rows,current,holdout+seen)
                    if pair is None: break
                    a,b=pair[:2]
                seen.append(pair_key(a,b))
                if truth[b]>truth[a]: a,b=b,a
                current={**current,'weights':learn_weights(current,byid[a],byid[b])}
            measure(method,current)
        measure('rent_only',{**p,'sort':'rent'})
        measure('distance_only',{**p,'sort':'distance'})
        measure('static_weights',p)
        learn('random_feedback');learn('active_feedback')
    return {'seed':SEED,'synthetic_profiles':PROFILES,'comparisons_per_profile':INTERACTIONS,
            'held_out_pairs_per_profile':30,'candidate_listings_per_profile':15,
            'scope':'Synthetic oracle with linear latent preferences; not real-user effectiveness.',
            'metrics':{name:{'ndcg_at_5':round(statistics.mean(x[0] for x in values),4),
                             'heldout_pair_accuracy':round(statistics.mean(x[1] for x in values),4)}
                       for name,values in metrics.items()}}

if __name__=='__main__':
    result=evaluate()
    payload=json.dumps(result,indent=2)+'\n'
    (ROOT/'docs/evaluation.json').write_text(payload)
    print(payload)
