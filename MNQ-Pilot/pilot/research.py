"""Chronological logistic-regression candidate evaluation; no automatic promotion.

Training labels describe the baseline exit policy's final net profitability, not TP touch probability.
"""
import math,json,statistics
from pathlib import Path

FEATURES=['directional_vwap_slope','directional_delta','directional_body','vwap_distance_atr','classified_volume_fraction','log_volume','atr']

def strategy_summary(trades):
    groups={}
    for t in trades:
        key=(t.get('strategy','Unknown'),t.get('paper_session','ny'),t.get('model_version','baseline'))
        groups.setdefault(key,[]).append(t)
    result=[]
    for (name,session,version),rows in sorted(groups.items()):
        clean=[t for t in rows if not t.get('data_gap')]
        gains=sum(max(0,t['net']) for t in clean);losses=-sum(min(0,t['net']) for t in clean)
        net=sum(t['net'] for t in clean);n=len(clean)
        # Additional two adverse ticks at BOTH entry and exit, on every contract.
        stress=net-sum(t['quantity']*2*2*.5 for t in clean)
        result.append({'strategy':name,'session':session,'version':version,'trades':n,
                       'excluded_gap_trades':len(rows)-n,'win_rate':sum(t['net']>0 for t in clean)/n if n else None,
                       'net':round(net,2),'mean_net':round(net/n,2) if n else None,
                       'profit_factor':round(gains/losses,2) if losses else None,
                       'extra_2_ticks_each_side_net':round(stress,2),
                       'status':'Unvalidated observational paper results'})
    return result
def sigmoid(z):return 1/(1+math.exp(-max(-30,min(30,z))))
def fit(rows):
    n=len(FEATURES);means=[statistics.mean(r['features'][i] for r in rows) for i in range(n)]
    scales=[max(1e-6,statistics.pstdev(r['features'][i] for r in rows)) for i in range(n)]
    xs=[[1]+[(r['features'][i]-means[i])/scales[i] for i in range(n)] for r in rows]
    ys=[int(r['net']>0) for r in rows];w=[0.]*(n+1)
    for _ in range(500):
        grad=[0.]*(n+1)
        for x,y in zip(xs,ys):
            error=sigmoid(sum(a*b for a,b in zip(w,x)))-y
            for j in range(n+1):grad[j]+=error*x[j]
        for j in range(n+1):w[j]-=.05*(grad[j]/len(xs)+(.01*w[j] if j else 0))
    return {'weights':w,'means':means,'scales':scales,'features':FEATURES}
def predict(model,features):
    x=[1]+[(v-m)/s for v,m,s in zip(features,model['means'],model['scales'])]
    return sigmoid(sum(a*b for a,b in zip(x,model['weights'])))
def metrics(rows,ps):
    brier=sum((p-int(r['net']>0))**2 for r,p in zip(rows,ps))/len(rows)
    equity=peak=drawdown=0
    for r in rows:equity+=r['net'];peak=max(peak,equity);drawdown=max(drawdown,peak-equity)
    return {'trades':len(rows),'net':round(equity,2),'mean_net':round(equity/len(rows),2),'max_drawdown':round(drawdown,2),'brier':round(brier,4)}
def train_candidate(trades,output):
    rows=sorted([r for r in trades if r.get('source') in ('replay','shadow') and not r.get('data_gap') and len(r.get('features',[]))==len(FEATURES)],key=lambda r:r['opened'])
    days=sorted(set(r['opened'][:10] for r in rows))
    if len(rows)<200 or len(days)<20:raise ValueError(f'Need at least 200 non-demo closed trades over 20 days; currently {len(rows)} trades / {len(days)} days')
    a=max(1,int(len(days)*.6));b=max(a+1,int(len(days)*.8))
    groups=[[r for r in rows if r['opened'][:10] in d] for d in [days[:a],days[a:b],days[b:]]]
    train,val,test=groups
    if min(map(len,groups))<20:raise ValueError('Each chronological partition needs at least 20 trades')
    if len(set(r['net']>0 for r in train))<2:raise ValueError('Training requires both profitable and losing examples')
    model=fit(train);vp=[predict(model,r['features']) for r in val]
    choices=[]
    for threshold in [.45,.50,.55,.60,.65,.70]:
        selected=[r for r,p in zip(val,vp) if p>=threshold]
        if len(selected)>=20:choices.append((sum(r['net'] for r in selected)/len(selected),threshold))
    if not choices:raise ValueError('Too few validation trades pass candidate thresholds')
    threshold=max(choices)[1];tp=[predict(model,r['features']) for r in test]
    selected=[r for r,p in zip(test,tp) if p>=threshold];sp=[p for p in tp if p>=threshold]
    if not selected:raise ValueError('No held-out trades pass the validation-selected threshold')
    baseline_rate=statistics.mean(r['net']>0 for r in train)
    baseline=metrics(test,[baseline_rate]*len(test));candidate=metrics(selected,sp)
    bins=[]
    for low in [0,.2,.4,.6,.8]:
        pairs=[(r,p) for r,p in zip(test,tp) if low<=p<low+.2 or low==.8 and p==1]
        if pairs:bins.append({'range':[low,round(low+.2,1)],'n':len(pairs),'predicted':statistics.mean(p for r,p in pairs),'observed':statistics.mean(r['net']>0 for r,p in pairs)})
    report={'status':'Research candidate only — not deployed','threshold':threshold,'model':model,'baseline_test':baseline,'candidate_test':candidate,
            'full_test_brier':metrics(test,tp)['brier'],'calibration_bins':bins,
            'partitions':{'train_days':days[:a],'validation_days':days[a:b],'test_days':days[b:]},
            'limitations':['Labels come from filled baseline trades; skipped setup outcomes are not yet simulated.','Filtering trades changes daily lockouts. A full strategy replay is required before any promotion.','This is one held-out split, not completed walk-forward or live validation.','No model is automatically loaded by the execution engine.']}
    Path(output).write_text(json.dumps(report,indent=2))
    return report
