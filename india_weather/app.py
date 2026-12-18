import joblib
import pandas as pd
import streamlit as st
from weather import ROOT,LOC,VARS,fetch,features
st.set_page_config(page_title='India Weather ML',layout='wide')
st.title('India Weather Forecast | Machine Learning')
st.caption('Capital-city estimates, not statewide averages or official weather warnings.')
if not (ROOT/'model.joblib').exists():
    st.error('Train the model first: python train.py'); st.stop()
@st.cache_resource
def load(): return joblib.load(ROOT/'model.joblib')
@st.cache_data(ttl=3600)
def history(state,start,end):
    loc=next(x for x in LOC.itertuples(index=False) if x.state==state)
    return fetch(loc,start,end,recent=True)
bundle=load(); state=st.selectbox('State',LOC.state); city=LOC.loc[LOC.state==state,'city'].iloc[0]
st.write('Observation location: '+city)
today=pd.Timestamp.now(tz='Asia/Kolkata').date(); yesterday=today-pd.Timedelta(days=1)
try:
    hist=history(state,today-pd.Timedelta(days=30),yesterday)
    future=pd.DataFrame({'date':[pd.Timestamp(today)],'state':[state]})
    row=features(pd.concat([hist,future],ignore_index=True)).tail(1)[bundle['columns']]
    if row.isna().any().any(): raise ValueError('Recent weather has missing observations')
    pred={v:float(m.predict(row)[0]) for v,m in bundle['models'].items()}; pred[VARS[2]]=max(0,pred[VARS[2]])
    pred[VARS[0]]=max(pred[VARS[0]],pred[VARS[1]])
    st.subheader(f'ML estimate for {today}')
    for col,label,v,unit in zip(st.columns(3),['Maximum temperature','Minimum temperature','Precipitation'],VARS,['°C','°C','mm']): col.metric(label,f'{pred[v]:.1f} {unit}')
    st.subheader('Recent daily temperatures'); st.line_chart(hist.set_index('date')[VARS[:2]])
    st.subheader('Recent precipitation (mm)'); st.bar_chart(hist.set_index('date')[VARS[2]])
except Exception as e: st.error(f'Unable to retrieve recent weather or predict: {e}')
st.subheader('Held-out test metrics (before final refit)'); st.dataframe(pd.DataFrame(bundle['metrics']).T)
st.caption('Historical and recent weather: Open-Meteo. Recent inputs are model-derived estimates. Experimental forecast; not for safety-critical decisions.')
