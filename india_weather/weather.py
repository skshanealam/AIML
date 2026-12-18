from pathlib import Path
import time
import requests
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parent
LOC=pd.read_csv(ROOT/'locations.csv')
VARS=['temperature_2m_max','temperature_2m_min','precipitation_sum']

def fetch(loc,start,end,recent=False):
    url='https://api.open-meteo.com/v1/forecast' if recent else 'https://archive-api.open-meteo.com/v1/archive'
    params=dict(latitude=loc.latitude,longitude=loc.longitude,start_date=str(start),end_date=str(end),daily=','.join(VARS),timezone='Asia/Kolkata')
    for i in range(4):
        try:
            r=requests.get(url,params=params,timeout=90); r.raise_for_status()
            d=pd.DataFrame(r.json()['daily']).rename(columns={'time':'date'})
            d['date']=pd.to_datetime(d.date); d['state']=loc.state
            return d
        except (requests.RequestException,KeyError):
            if i==3: raise
            time.sleep(2**i)

def features(df):
    df=df.sort_values('date').copy().set_index('date').asfreq('D').reset_index()
    df['state']=df.state.ffill().bfill()
    day=df.date.dt.dayofyear
    df['sin_day']=np.sin(2*np.pi*day/365.25); df['cos_day']=np.cos(2*np.pi*day/365.25)
    for v in VARS:
        for lag in (1,2,3,7,14): df[f'{v}_lag{lag}']=df[v].shift(lag)
        for w in (3,7,14): df[f'{v}_mean{w}']=df[v].shift(1).rolling(w).mean()
    return df
