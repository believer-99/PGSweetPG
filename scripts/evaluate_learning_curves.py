"""Controlled synthetic-oracle benchmark: paired budgets, noise, and hard constraints.
No real user outcomes; not evidence of market or scientific novelty.
"""
from pathlib import Path
from itertools import combinations
import json,math,random,statistics,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from engine import CITIES,FEATURES,normalize_preferences,features,rank_listings,learn_weights,informative_pair,pair_key
from scripts.evaluate_ranker import ndcg
SEED=20261227
BUDGETS=(0,1,2,4,8)
PROFILES=100

def evaluate(noise):
    rng=random.Random(SEED);data=json.loads((ROOT/'data/demo.json').read_text());scores={m:{b:[] for b in BUDGETS} for m in ('static','random','active')}
    violations=0;returned=0
    for i in range(PROFILES):
        city=list(CITIES)[i%len(CITIES)];p=normalize_preferences({'city':city,'office':rng.choice(list(CITIES[city]['areas'].values())),'preferred':['wifi','ac','food','laundry'],'nearby':['metro','mall']})
        rows=[r for r in data if r['city']==city];byid={r['id']:r for r in rows}
        weights=[rng.gammavariate(.65,1) for _ in FEATURES];weights=[w/sum(weights) for w in weights]
        truth={r['id']:sum(w*(f[k] if f[k] is not None else .35) for w,k in zip(weights,FEATURES)) for r in rows for f,_ in [features(r,p)]}
        pairs=list(combinations(byid,2));rng.shuffle(pairs);heldout=pairs[:30];pool=pairs[30:]
        oracle_best=max(truth,key=truth.get)
        def measure(method,b,current):
            order=[r['id'] for r in rank_listings(rows,current)];pos={x:j for j,x in enumerate(order)}
            comparable=[(a,z) for a,z in heldout if abs(truth[a]-truth[z])>1e-9]
            scores[method][b].append({'ndcg_at_5':ndcg(order,truth,5),'ndcg_at_10':ndcg(order,truth,10),
                'pair_agreement':sum((pos[a]<pos[z])==(truth[a]>truth[z]) for a,z in comparable)/len(comparable),
                'best_in_top3':float(oracle_best in order[:3])})
        for b in BUDGETS:measure('static',b,p)
        for method in ('random','active'):
            current=p;seen=[];mr=random.Random(SEED+1000*i+(0 if method=='random' else 1));measure(method,0,current)
            for step in range(1,9):
                if method=='random':a,b=mr.choice([x for x in pool if pair_key(*x) not in seen])
                else:
                    pair=informative_pair(rows,current,heldout+seen)
                    if pair is None:break
                    a,b=pair[:2]
                seen.append(pair_key(a,b))
                if truth[b]>truth[a]:a,b=b,a
                if mr.random()<noise:a,b=b,a
                current={**current,'weights':learn_weights(current,byid[a],byid[b])}
                if step in BUDGETS:measure(method,step,current)
            # If no more informative pairs, carry the last model forward.
            for b in BUDGETS:
                if len(scores[method][b])<i+1:measure(method,b,current)
        # Independent strict-budget/Wi-Fi constraint audit (not just reusing matches()).
        strict=normalize_preferences({**p,'max_rent':10000,'required':['wifi'],'include_unknown':False})
        result=rank_listings(rows,strict);returned+=len(result)
        violations+=sum(not (r['rent'] is not None and r['rent']<=10000 and r['amenities'].get('wifi') is True) for r in result)
    means={m:{str(b):{k:round(statistics.mean(r[k] for r in vals),4) for k in vals[0]} for b,vals in budgets.items()} for m,budgets in scores.items()}
    paired=[a['pair_agreement']-b['pair_agreement'] for a,b in zip(scores['active'][8],scores['static'][8])]
    br=random.Random(SEED+1);boot=sorted(statistics.mean(br.choices(paired,k=len(paired))) for _ in range(2000))
    return {'choice_flip_probability':noise,'metrics_by_comparison_budget':means,'active_minus_static_pair_agreement_at_8':round(statistics.mean(paired),4),'paired_bootstrap_95pct_interval':[round(boot[50],4),round(boot[1949],4)],'strict_constraint_audit':{'returned':returned,'violations':violations}}
if __name__=='__main__':
    result={'seed':SEED,'synthetic_profiles':PROFILES,'heldout_pairs_per_profile':30,'comparison_budgets':list(BUDGETS),'scope':'Fictional 15-candidate city lists; held-out pairs (not held-out properties), oracle shares features with ranker. Bootstrap intervals describe simulation only.','scenarios':[evaluate(0),evaluate(.15)]}
    (ROOT/'docs/learning_curves.json').write_text(json.dumps(result,indent=2)+'\n')
    for s in result['scenarios']:
        print('Noise',s['choice_flip_probability'],'at 8:',{k:v['8'] for k,v in s['metrics_by_comparison_budget'].items()},'audit',s['strict_constraint_audit'],'CI',s['paired_bootstrap_95pct_interval'])
