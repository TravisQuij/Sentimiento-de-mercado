# Market Sentiment Pro 1.1

Streamlit app with best-effort live public data:
- FRED series: VIXCLS, NFCI, BAMLH0A0HYM2, T10Y2Y, UNRATE, CPIAUCSL, M2SL, WALCL, SP500, STLFSI4, BAMLC0A0CM.
- CNN Fear & Greed (best-effort endpoint; may fail/change).
- Alternative.me crypto Fear & Greed (90 observations).
- CoinGecko global market data (may rate limit).

Run:
```bash
pip install -r requirements.txt
streamlit run app.py
```
Deploy: upload app.py and requirements.txt to GitHub, create app in Streamlit Community Cloud. No API keys embedded.
Scores are descriptive heuristics and are not backtested. Data source APIs can change or impose limits.
