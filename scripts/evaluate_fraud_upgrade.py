"""Fixed-threshold offline screening benchmark; no model training or tuning."""
import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter
import re
import unicodedata

import pandas as pd
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support, average_precision_score
from sklearn.model_selection import StratifiedGroupKFold
from backend import content_risk
from backend.fraud_classifier import classify, THRESHOLD, MODEL_ID, REVISION

SEED=42
FIELDS=('title','location','department','salary_range','company_profile','description','requirements','benefits')

def norm(text):
    return ' '.join(re.findall(r'[^\W_]+',unicodedata.normalize('NFKC',str(text)).casefold()))

def digest(text): return hashlib.sha256(text.encode()).hexdigest()

def digest_file(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def prepare(df):
    df=df[df['fraudulent'].isin([0,1])].copy()
    fields=[f for f in FIELDS if f in df.columns]
    df['ad']=df[fields].fillna('').astype(str).apply(lambda row:'\n'.join(f'{k}: {v}' for k,v in row.items() if v.strip()),axis=1)
    # Deduplicate normalized actual content, not metadata or job id; conflicting labels removed.
    df['text_key']=df['ad'].map(lambda s:digest(norm(s)))
    df=df[df['ad'].str.strip().ne('')]
    conflict=df.groupby('text_key')['fraudulent'].transform('nunique')>1
    df=df[~conflict].drop_duplicates('text_key').copy()
    profile=df.get('company_profile',pd.Series('',index=df.index)).fillna('').map(norm)
    desc=df['description'].fillna('').map(norm)
    # Group connected exact company profiles or exact descriptions; no near-duplicate guarantee.
    parent=list(range(len(df))); seen={}
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    for i,(p,d) in enumerate(zip(profile,desc)):
        for kind,key in [('company',p),('description',d)]:
            if len(key)<80: continue
            token=(kind,digest(key))
            if token in seen: parent[find(i)]=find(seen[token])
            else: seen[token]=i
    df['group']=[find(i) for i in range(len(df))]
    return df

def metrics(y,pred,scores=None):
    # None is an abstention. Recall denominator includes all frauds, even abstentions.
    valid=[(a,b) for a,b in zip(y,pred) if b is not None]
    tn,fp,fn,tp=confusion_matrix([a for a,b in valid],[b for a,b in valid],labels=[0,1]).ravel().tolist()
    pos=sum(y); neg=len(y)-pos
    precision=tp/(tp+fp) if tp+fp else 0
    recall=tp/pos if pos else 0
    result={'cases':len(y),'fraud_cases':pos,'classified':len(valid),'coverage':len(valid)/len(y),
      'abstentions':len(y)-len(valid),'fraud_abstentions':sum(a==1 and b is None for a,b in zip(y,pred)),
      'precision':precision,'recall_all_fraud':recall,'f1_all_fraud':2*precision*recall/(precision+recall) if precision+recall else 0,
      'false_positive_rate_all_genuine':fp/neg if neg else 0,'confusion_matrix_classified_only':[[tn,fp],[fn,tp]]}
    if scores is not None:
        pairs=[(a,s) for a,s in zip(y,scores) if s is not None]
        if len({a for a,s in pairs})==2: result['average_precision_classified_only']=float(average_precision_score([a for a,s in pairs],[s for a,s in pairs]))
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('csv',type=Path)
    p.add_argument('--per-class',type=int,default=100,help='Fixed stratified sample from the holdout; 0 means entire holdout')
    p.add_argument('--rules-only',action='store_true');p.add_argument('--with-llm',action='store_true',help='Also run actual Qwen plus rules on the same frozen sample (slow).');p.add_argument('--independent',action='store_true',help='Use an independently labeled CSV, not the EMSCAD fold.');p.add_argument('--output',type=Path,default=Path('data/evaluation/fraud-upgrade'))
    a=p.parse_args();df=pd.read_csv(a.csv)
    if not {'description','fraudulent'}.issubset(df):p.error('Expected an EMSCAD CSV with description and fraudulent.')
    df=prepare(df)
    if a.independent:
        hold=list(range(len(df)))
    else:
        splitter=StratifiedGroupKFold(n_splits=5,shuffle=True,random_state=SEED)
        _,hold=next(splitter.split(df,df.fraudulent,df.group))
    pool=df.iloc[hold].copy()
    if a.per_class<0:p.error('--per-class must be >= 0')
    if a.per_class:
        pool=pd.concat([g.sample(n=min(len(g),a.per_class),random_state=SEED) for _,g in pool.groupby('fraudulent')]).sample(frac=1,random_state=SEED)
    if pool.fraudulent.nunique()!=2:p.error('Holdout must contain both classes.')
    y=pool.fraudulent.astype(int).tolist();rule_preds=[];model_preds=[];combined=[];llm_preds=[];scores=[];records=[];t=perf_counter()
    for i,(_,row) in enumerate(pool.iterrows(),1):
        # This is the actual upgraded deterministic content engine, without Qwen or network calls.
        result=content_risk.assess_content(row.ad,use_llm=False)
        rule=int(any(x.certainty=='confirmed_in_text' for x in result.indicators))
        if a.with_llm:
            from unittest.mock import patch
            # Benchmark the Qwen + rules path independently of the optional classifier.
            with patch.object(content_risk,'classify',return_value=None):
                qr=content_risk.assess_content(row.ad,use_llm=True)
            llm_preds.append(1 if any(x.certainty=='confirmed_in_text' for x in qr.indicators) else 0 if qr.analysis_status=='complete' else None)
        signal=None if a.rules_only else classify(row.ad,force=True)
        score=signal.score if signal and signal.status=='complete' else None
        flag=int(score>=THRESHOLD) if score is not None else None
        hybrid=1 if rule or flag==1 else (0 if flag==0 else None)
        rule_preds.append(rule);model_preds.append(flag);combined.append(hybrid);scores.append(score)
        records.append({'id':row.text_key,'actual':int(row.fraudulent),'rules_flag':rule,'model_flag':flag,'hybrid_review_flag':hybrid,'score':score,'status':signal.status if signal else 'not_run','qwen_plus_rules':llm_preds[-1] if a.with_llm else None})
        if i%25==0 or i==len(pool):print(f'{i}/{len(pool)} screened',flush=True)
    report={'dataset_sha256':digest_file(a.csv),'seed':SEED,'split':'independent CSV; exact duplicates removed' if a.independent else 'first fold StratifiedGroupKFold 5; normalized exact description/profile groups; not near-duplicate proof','holdout_cases':len(hold),'sample_cases':len(y),'sample_fraud':sum(y),'sample_is_fraud_enriched':bool(a.per_class),'model':MODEL_ID,'revision':REVISION,'threshold':THRESHOLD,'no_training_or_threshold_tuning':True,'seconds':round(perf_counter()-t,3),'methods':{'majority':metrics(y,[0]*len(y)),'upgraded_rules':metrics(y,rule_preds)}}
    if a.with_llm:report['methods']['qwen_plus_rules']=metrics(y,llm_preds)
    if not a.rules_only:report['methods'].update(experimental_classifier=metrics(y,model_preds,scores),experimental_hybrid_review=metrics(y,combined))
    a.output.mkdir(parents=True,exist_ok=True);(a.output/'metrics.json').write_text(json.dumps(report,indent=2),encoding='utf-8');(a.output/'predictions.json').write_text(json.dumps(records,indent=2),encoding='utf-8');print(json.dumps(report,indent=2))
    if not a.rules_only and not any(s is not None for s in scores):raise SystemExit('No classifier outputs completed. Check installation; no model accuracy established.')

if __name__=='__main__':main()
