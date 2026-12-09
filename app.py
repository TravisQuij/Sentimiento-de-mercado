import streamlit as st
import pandas as pd, numpy as np, requests, time
from datetime import datetime, timezone
import plotly.graph_objects as go

st.set_page_config(page_title="Market Sentiment Pro",page_icon="📊",layout="wide")
st.markdown("""<style>
.stApp{background:#07101c;color:#e8f0fb}.block-container{padding-top:1.2rem}
[data-testid="stMetric"]{background:#0d1a2a;border:1px solid #203149;padding:14px;border-radius:12px}
h1,h2,h3{letter-spacing:-.3px}
</style>""",unsafe_allow_html=True)

FRED_BASE="https://fred.stlouisfed.org/graph/fredgraph.csv?id="
HEAD={"User-Agent":"MarketSentimentPro/1.1 contact: user"}
@st.cache_data(ttl=3600,show_spinner=False)
def fred(series):
    r=requests.get(FRED_BASE+series,timeout=18,headers=HEAD);r.raise_for_status()
    d=pd.read_csv(pd.io.common.StringIO(r.text));d.columns=["date","value"]
    d["value"]=pd.to_numeric(d.value,errors="coerce");return d.dropna()
@st.cache_data(ttl=1800,show_spinner=False)
def feargreed_stock():
    # Alternative.me endpoint commonly provides crypto F&G only; stock index source uses CNN page and may block.
    # This fetcher attempts CNN public page JSON-like embedded data, labels unavailable if parsing changes.
    urls=["https://production.dataviz.cnn.io/index/fearandgreed/graphdata/"]
    for u in urls:
        try:
            r=requests.get(u,timeout=12,headers={"User-Agent":"Mozilla/5.0"});r.raise_for_status()
            j=r.json(); val=float(j["fear_and_greed"]["score"])
            rating=j["fear_and_greed"].get("rating","")
            hist=j.get("fear_and_greed_historical",{}).get("data",[])
            return val,rating,hist,"CNN Fear & Greed"
        except Exception: pass
    return None,None,None,"CNN endpoint unavailable"
@st.cache_data(ttl=1800,show_spinner=False)
def feargreed_crypto():
    r=requests.get("https://api.alternative.me/fng/?limit=90&format=json",timeout=12,headers=HEAD);r.raise_for_status()
    j=r.json()["data"]; latest=j[0]
    return int(latest["value"]),latest["value_classification"],j
@st.cache_data(ttl=1800,show_spinner=False)
def crypto_market():
    # CoinGecko public global endpoint (rate limits possible)
    r=requests.get("https://api.coingecko.com/api/v3/global",timeout=12,headers=HEAD);r.raise_for_status()
    d=r.json()["data"]
    return d.get("market_cap_change_percentage_24h_usd"),d.get("market_cap_percentage",{}).get("btc"),d.get("total_market_cap",{}).get("usd"),d.get("total_volume",{}).get("usd")
def get_series(sid):
    try:
        d=fred(sid)
        if len(d)<2:return None,None,None
        return float(d.value.iloc[-1]),str(d.date.iloc[-1]),d
    except Exception:return None,None,None
def clamp(x):return int(np.clip(round(x),1,100))
def percentile(d,val,inverse=False):
    a=d.value.tail(1300).dropna()
    if len(a)<25:return 50
    p=100*(a<=val).mean()
    return clamp(100-p if inverse else p)
def score_growth(d,period=12):
    a=d.value.dropna()
    if len(a)<=period:return 50
    g=a.iloc[-1]/a.iloc[-period-1]-1
    return clamp(50+g*450)
def score_trend(d,lookback=126):
    a=d.value.dropna()
    if len(a)<lookback+1:return 50
    ret=a.iloc[-1]/a.iloc[-lookback-1]-1
    return clamp(50+ret*250)
def classify(x):
    return "Extreme Fear" if x<20 else "Fear" if x<40 else "Neutral" if x<60 else "Greed" if x<80 else "Extreme Greed"
def metric_card(label,value,help=None): st.metric(label,value,help=help)

st.title("📊 Market Sentiment Pro")
st.caption("Macro, equities & crypto · scoring transparente · datos públicos y fuentes externas")
st.warning("No es asesoramiento financiero ni un sistema predictivo validado. Los datos pueden tener retrasos, límites de API o cambios de endpoint.")
with st.sidebar:
    st.header("Controles")
    horizon=st.selectbox("Horizonte",["Largo plazo · 12m+","Medio plazo · 3–12m","Táctico · semanas"])
    if st.button("↻ Actualizar fuentes"): st.cache_data.clear()
    st.caption("Caché: FRED 1 h · Fear & Greed / CoinGecko 30 min")
    st.markdown("Scores orientativos 1–100. 100 = contexto más favorable, no garantía de rentabilidad.")

# Fetch core macro proxies
spec=[
("VIX (volatilidad)","VIXCLS","inverse_percentile",.14),
("NFCI (condiciones financieras)","NFCI","inverse_percentile",.12),
("High Yield OAS (spread crédito)","BAMLH0A0HYM2","inverse_percentile",.10),
("Curva 10y–2y","T10Y2Y","percentile",.06),
("Tasa desempleo","UNRATE","inverse_percentile",.06),
("CPI índice","CPIAUCSL","trend_context",.05),
("M2 EEUU","M2SL","growth",.08),
("Balance Fed (WALCL)","WALCL","growth",.07),
("S&P 500","SP500","trend",.10),
("Fed Financial Stress proxy (NFCI ya incluido)","STLFSI4","inverse_percentile",.04),
("Investment Grade OAS"," BAMLC0A0CM","inverse_percentile",.04)
]
# Correct FRED series id trim
spec=[(a,b.strip(),c,w) for a,b,c,w in spec]
rows=[]; series_data={}
for name,sid,mode,w in spec:
    val,date,d=get_series(sid)
    if val is None:
        rows.append({"Indicador":name,"Serie":sid,"Valor":"N/D","Fecha":"—","Score":None,"Peso":w,"Estado":"Fuente no disponible"}); continue
    series_data[sid]=(val,date,d)
    if mode=="inverse_percentile": sc=percentile(d,val,True)
    elif mode=="percentile": sc=percentile(d,val,False)
    elif mode=="growth": sc=score_growth(d,12)
    elif mode=="trend": sc=score_trend(d,126)
    else:
        # CPI: reward moderate annual inflation, penalize acceleration/deceleration extremes with a simple range proxy
        a=d.value.dropna(); yoy=(a.iloc[-1]/a.iloc[-13]-1)*100 if len(a)>13 else 3
        sc=clamp(85-abs(yoy-2.5)*15)
    rows.append({"Indicador":name,"Serie":sid,"Valor":round(val,4),"Fecha":date,"Score":sc,"Peso":w,"Estado":"OK"})
macro=pd.DataFrame(rows); avail=macro[macro.Score.notna()].copy()
if len(avail):
    avail["w"]=avail.Peso/avail.Peso.sum();macro_score=round((avail.Score*avail.w).sum())
else:macro_score=50
# Equity fear greed
eqfg,eqrating,eqhist,eqsource=feargreed_stock()
# Crypto
try: cval,crating,chist=feargreed_crypto(); crypto_fg_score=int(cval); crypto_fresh=datetime.fromtimestamp(int(chist[0]["timestamp"]),timezone.utc).strftime("%Y-%m-%d")
except Exception: cval=None;crating=None;chist=[];crypto_fg_score=50;crypto_fresh="N/D"
try: capchg,btcdom,totalcap,volume=crypto_market()
except Exception:capchg=btcdom=totalcap=volume=None
# Overall equities weighted macro + CNN F&G + breadth proxy S&P trend; explicit confidence
sp=series_data.get("SP500")
sp_score=score_trend(sp[2],126) if sp else 50
eqscore=round(macro_score*.60+(eqfg if eqfg is not None else 50)*.20+sp_score*.20)
# Crypto score based on f&g contrarian: neutral around 50, extreme greed penalized and extreme fear modestly rewarded only as sentiment/opportunity proxy
crypto_sent_score=clamp(100-crypto_fg_score*.65+35) if cval is not None else 50
crypto_momentum=clamp(50+(capchg or 0)*4) if capchg is not None else 50
cryptoscore=round(crypto_sent_score*.45+crypto_momentum*.25+macro_score*.15+sp_score*.15)
# UI
tabs=st.tabs(["🌐 Panorama","📈 Acciones","₿ Criptomonedas","🧪 Metodología & backtest"])
with tabs[0]:
    a,b,c,d=st.columns(4)
    a.metric("Global Risk Context",f"{macro_score}/100", "Macro / crédito / liquidez proxies")
    b.metric("Equity Sentiment",f"{eqscore}/100", classify(eqfg) if eqfg is not None else "CNN F&G no disponible")
    c.metric("Crypto Sentiment",f"{cryptoscore}/100",classify(cval) if cval is not None else "F&G API no disponible")
    d.metric("Series macro activas",f"{len(avail)}/{len(spec)}")
    st.progress(macro_score/100)
    st.subheader("Mapa de indicadores macro")
    st.dataframe(macro[["Indicador","Serie","Valor","Fecha","Score","Estado"]],hide_index=True,use_container_width=True)
    st.caption("Scores percentiles históricos o heurísticos según indicador; no todos representan dirección alcista (p. ej. estrés/spreads invertidos).")
    if len(avail):
        fig=go.Figure(go.Bar(x=avail.Score,y=avail.Indicador,orientation="h",marker_color=["#25cc91" if x>=65 else "#efbd4b" if x>=45 else "#f36a75" for x in avail.Score]))
        fig.update_layout(template="plotly_dark",height=480,xaxis_range=[0,100],title="Puntuación normalizada por factor")
        st.plotly_chart(fig,use_container_width=True)
with tabs[1]:
    st.header("Mercado de acciones")
    x,y,z=st.columns(3)
    x.metric("CNN Fear & Greed",f"{eqfg:.1f}/100" if eqfg is not None else "No disponible",eqrating or (classify(eqfg) if eqfg is not None else "Endpoint/parseo no accesible"))
    y.metric("S&P 500 momentum proxy",f"{sp_score}/100")
    z.metric("Macro score",f"{macro_score}/100")
    st.markdown("**Interpretación:** el CNN Fear & Greed es un indicador propietario de sentimiento; si su endpoint público no responde, se muestra explícitamente N/D y no se sustituye por un dato inventado.")
    st.markdown("**Mejoras aún necesarias para equity:** amplitud (% sobre 50/200DMA), ETF flows, put/call, positioning CFTC, forward P/E, CAPE y ERP. Requieren proveedores estables/licencias o APIs y su integración.")
    if sp:
        h=sp[2].tail(500);f=go.Figure(go.Scatter(x=h.date,y=h.value,mode="lines",line=dict(color="#4ba3ff",width=2)))
        f.update_layout(template="plotly_dark",height=320,title="S&P 500 (serie FRED, cuando disponible)")
        st.plotly_chart(f,use_container_width=True)
with tabs[2]:
    st.header("₿ Sentimiento y régimen cripto")
    st.caption("Fear & Greed de Alternative.me, métricas agregadas de CoinGecko y contexto macro. Crypto F&G es un indicador de sentimiento, no una valoración.")
    q1,q2,q3,q4=st.columns(4)
    q1.metric("Crypto Fear & Greed",f"{cval}/100" if cval is not None else "N/D",crating)
    q2.metric("Crypto Composite",f"{cryptoscore}/100",classify(cryptoscore))
    q3.metric("Market cap global 24h",f"{capchg:+.2f}%" if capchg is not None else "N/D")
    q4.metric("Dominancia BTC",f"{btcdom:.1f}%" if btcdom is not None else "N/D")
    if cval is not None:
        st.progress(cval/100)
        st.write(f"Fear & Greed original: **{classify(cval)}** · observación {crypto_fresh} · valor bruto {cval}.")
    st.subheader("Crypto F&G — últimos datos")
    if chist:
        cd=pd.DataFrame(chist);cd["date"]=pd.to_datetime(cd.timestamp.astype(int),unit="s",utc=True);cd["value"]=cd.value.astype(int);cd=cd.sort_values("date")
        fig=go.Figure(go.Scatter(x=cd.date,y=cd.value,mode="lines",line=dict(color="#f3a64b",width=2),fill="tozeroy"))
        fig.update_layout(template="plotly_dark",height=300,yaxis_range=[0,100],title="Alternative.me Fear & Greed (hasta 90 observaciones)")
        st.plotly_chart(fig,use_container_width=True)
    st.markdown("### Lectura del score cripto")
    st.write("Composición heurística: sentimiento contrarian (45%), cambio de capitalización global 24h (25%), contexto macro (15%) y momentum proxy de S&P (15%). No es un score cripto validado ni sustituye datos de BTC/ETH, funding, open interest, liquidaciones, stablecoin supply o flujos ETF.")
    st.markdown("**Datos de mercado agregados**")
    st.write({"Market cap USD":totalcap,"Volumen 24h USD":volume,"BTC dominance %":btcdom})
with tabs[3]:
    st.header("Metodología, validación y mejoras")
    st.markdown("""
### Componentes
- **Macro/Risk:** VIX, NFCI, spreads HY e IG, curva 10y–2y, desempleo, CPI, M2 y balance Fed.
- **Acciones:** compuesto de macro (60%), CNN Fear & Greed (20%, si accesible) y momentum S&P (20%).
- **Cripto:** sentimiento inverso parcial (45%), variación market cap 24h (25%), macro (15%), momentum proxy (15%).

### Normalización
- Percentiles empíricos en una ventana aproximada de 5 años para variables de estrés.
- Momentum y crecimiento con transformaciones heurísticas acotadas 1–100.
- Peso re-normalizado si una serie no está disponible. Se reportan series OK/N/D.

### Advertencias
- El CNN endpoint puede cambiar, bloquearse o no ser una API pública contractual. Se detecta y marca N/D.
- CoinGecko y Alternative.me pueden aplicar límites o cambiar formatos.
- M2, balance Fed y CPI son series lentas; VIX/SP500 son más frecuentes. No confundir la última observación de cada serie con un snapshot sincronizado.
- Sin backtest walk-forward, costes, survivorship bias y calibración, los scores son paneles descriptivos, no señales de alpha.
""")
    st.markdown("### Backtesting (próxima capa)")
    st.info("Este MVP no presenta backtest fabricado. Para validarlo correctamente hay que almacenar snapshots históricos sincronizados de los scores, definir universo/benchmark y reglas de rebalanceo, y evaluar CAGR, volatilidad, max drawdown, Sharpe, turnover y costes fuera de muestra.")
st.divider()
st.caption("Market Sentiment Pro · MVP con datos live best-effort · Fuentes: FRED, CNN (si endpoint disponible), Alternative.me, CoinGecko. Actualización manual y caché.")
