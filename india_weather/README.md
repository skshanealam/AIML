# Indian State Weather Forecasting ML

Experimental one-day-ahead daily maximum/minimum temperature and precipitation regression for 28 state capital locations. Haryana and Punjab share Chandigarh. No union territories or statewide averages. Data source: Open-Meteo historical reanalysis (https://open-meteo.com/en/docs/historical-weather-api), recent inputs from forecast API past dates. Check attribution and usage limits before commercial deployment.

## Run locally
Python 3.11 recommended.
```
python -m venv .venv
```
Windows: `.venv\Scripts\activate`; Linux: `source .venv/bin/activate`.
```
pip install -r requirements.txt
python train.py
streamlit run app.py
```
Training downloads 2015–2025 daily data, saves CSV, evaluates on 2025 (training 2015–2024), then refits on all available data. Reuse downloaded data with `python train.py --csv data/weather.csv`. Lag and rolling features only use previous days; seasonal features and state encode location/time. MAE and RMSE compare against yesterday's value (persistence MAE). Rain is clipped to nonnegative values during evaluation; dashboard also enforces max >= min. Metrics reflect independent model predictions before dashboard temperature correction. No fabricated accuracy numbers. Recent API inputs may differ from historical reanalysis, and may be revised; a true operational backtest would use archived as-issued inputs. The app predicts today's full-day conditions using yesterday and earlier data; it is not a live observation or seven-day forecast.

## AWS EC2 (Mumbai, ap-south-1)
1. Train locally. Create an Ubuntu 24.04 x86_64 EC2 instance (e.g. t3.small), with an SSH key and encrypted EBS. Charges may apply. Security group: SSH TCP 22 and TCP 8501 from your own IP only for testing.
2. Upload this directory, including model.joblib, to the instance using SCP (replace placeholders): `scp -i key.pem -r india_weather ubuntu@PUBLIC_IP:~/`.
3. SSH: `ssh -i key.pem ubuntu@PUBLIC_IP`.
4. Run:
```
sudo apt-get update
sudo apt-get install -y docker.io
sudo systemctl enable --now docker
cd ~/india_weather
sudo docker build -t india-weather .
sudo docker run -d --restart unless-stopped --name india-weather -p 8501:8501 india-weather
sudo docker logs india-weather
```
5. Open `http://PUBLIC_IP:8501` from your permitted IP. For public production deployment, use a domain and TLS reverse proxy or HTTPS load balancer, restrict backend ingress, and configure monitoring/budgets. Terminate the instance and delete unneeded volumes/public IP allocations when finished to avoid charges.

## Limitations
Capital point data cannot represent a whole state. Historical reanalysis is not direct IMD station data. Rainfall extremes are difficult; model is not validated for warnings. Train periodically using newer complete historical data; rebuild container after retraining. Actual AWS deployment and live data retrieval require internet and your AWS account. No AWS resources are created by these files.
