import argparse
import json
import joblib
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from sklearn.pipeline import make_pipeline
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error
from weather import ROOT,LOC,VARS,fetch,features

def main():
    p=argparse.ArgumentParser(); p.add_argument('--start',default='2015-01-01'); p.add_argument('--end',default='2025-12-31'); p.add_argument('--cutoff',default='2025-01-01'); p.add_argument('--csv'); a=p.parse_args()
    if a.csv: raw=pd.read_csv(a.csv,parse_dates=['date'])
    else:
        frames=[]
        for loc in LOC.itertuples(index=False):
            print('Fetching',loc.state,flush=True); frames.append(fetch(loc,a.start,a.end))
        raw=pd.concat(frames,ignore_index=True)
    (ROOT/'data').mkdir(exist_ok=True); raw.to_csv(ROOT/'data/weather.csv',index=False)
    data=pd.concat([features(g) for _,g in raw.groupby('state')],ignore_index=True).dropna()
    cols=[c for c in data if c not in ['date',*VARS]]
    train=data[data.date<pd.Timestamp(a.cutoff)]; test=data[data.date>=pd.Timestamp(a.cutoff)]
    if train.empty or test.empty: raise ValueError('Need data on both sides of cutoff')
    models={}; metrics={}
    for v in VARS:
        prep=ColumnTransformer([('state',OneHotEncoder(handle_unknown='ignore',sparse_output=False),['state'])],remainder='passthrough')
        model=make_pipeline(prep,HistGradientBoostingRegressor(max_iter=150,random_state=42))
        model.fit(train[cols],train[v]); pred=model.predict(test[cols]); base=test[f'{v}_lag1']
        if v=='precipitation_sum': pred=pred.clip(min=0)
        metrics[v]={'MAE':mean_absolute_error(test[v],pred),'RMSE':mean_squared_error(test[v],pred)**.5,'persistence_MAE':mean_absolute_error(test[v],base)}
        model.fit(data[cols],data[v]); models[v]=model
    joblib.dump({'models':models,'columns':cols,'metrics':metrics},ROOT/'model.joblib')
    (ROOT/'metrics.json').write_text(json.dumps(metrics,indent=2)); print(json.dumps(metrics,indent=2))
if __name__=='__main__': main()
