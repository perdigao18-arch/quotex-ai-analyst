import io
import json
import os
from datetime import datetime

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Quotex AI Analyst", page_icon="📊", layout="wide")

st.title("Quotex AI Analyst")
st.caption("Versão 0.3 · Análise técnica experimental · Não executa operações")

st.warning(
    "Ferramenta educativa e experimental. Os sinais CALL/PUT/WAIT não são garantias "
    "nem recomendações financeiras. Teste primeiro em conta demo. Não existe ligação "
    "direta à Quotex nem recolha automática de preços."
)

with st.sidebar:
    st.header("Configurações")
    market = st.selectbox("Tipo de mercado", ["Normal", "OTC", "Não especificado"])
    expiry = st.selectbox("Expiração de referência", ["1 minuto", "5 minutos", "15 minutos"])
    payout = st.slider("Payout para backtest", 0.50, 0.95, 0.80, 0.01)
    st.caption("A classificação é baseada nos dados enviados, não no acesso à Quotex.")

uploaded = st.file_uploader("Carrega um CSV de velas M1", type=["csv"])
st.markdown("O CSV deve conter `timestamp, open, high, low, close`. `volume` é opcional.")

def rsi(series, period=14):
    delta = series.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/period, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

def enrich(df):
    d = df.copy()
    for c in ["open", "high", "low", "close"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d = d.dropna(subset=["open", "high", "low", "close"]).reset_index(drop=True)
    d["ema9"] = d.close.ewm(span=9, adjust=False).mean()
    d["ema21"] = d.close.ewm(span=21, adjust=False).mean()
    d["ema50"] = d.close.ewm(span=50, adjust=False).mean()
    d["rsi14"] = rsi(d.close)
    fast = d.close.ewm(span=12, adjust=False).mean()
    slow = d.close.ewm(span=26, adjust=False).mean()
    d["macd"] = fast - slow
    d["macd_signal"] = d.macd.ewm(span=9, adjust=False).mean()
    tr = pd.concat([
        d.high - d.low,
        (d.high - d.close.shift()).abs(),
        (d.low - d.close.shift()).abs()
    ], axis=1).max(axis=1)
    d["atr14"] = tr.rolling(14).mean()
    d["bull_engulf"] = (
        (d.close > d.open) & (d.close.shift() < d.open.shift()) &
        (d.close >= d.open.shift()) & (d.open <= d.close.shift())
    )
    d["bear_engulf"] = (
        (d.close < d.open) & (d.close.shift() > d.open.shift()) &
        (d.open >= d.close.shift()) & (d.close <= d.open.shift())
    )
    return d

def candle_signal(d):
    if len(d) < 55:
        return "WAIT", 0, ["São necessárias pelo menos 55 velas para uma leitura mais estável."]
    x = d.iloc[-1]
    score = 0
    reasons = []
    if x.ema9 > x.ema21 > x.ema50:
        score += 2; reasons.append("EMAs 9/21/50 alinhadas em alta.")
    elif x.ema9 < x.ema21 < x.ema50:
        score -= 2; reasons.append("EMAs 9/21/50 alinhadas em baixa.")
    else:
        reasons.append("EMAs sem alinhamento completo.")
    if x.macd > x.macd_signal:
        score += 1; reasons.append("MACD acima da linha de sinal.")
    elif x.macd < x.macd_signal:
        score -= 1; reasons.append("MACD abaixo da linha de sinal.")
    if pd.notna(x.rsi14):
        if 50 < x.rsi14 < 70:
            score += 1; reasons.append(f"RSI em zona de força compradora ({x.rsi14:.1f}).")
        elif 30 < x.rsi14 < 50:
            score -= 1; reasons.append(f"RSI em zona de força vendedora ({x.rsi14:.1f}).")
        elif x.rsi14 >= 70:
            reasons.append(f"RSI elevado ({x.rsi14:.1f}); risco de sobrecompra.")
        elif x.rsi14 <= 30:
            reasons.append(f"RSI baixo ({x.rsi14:.1f}); risco de sobrevenda.")
    if bool(x.bull_engulf):
        score += 1; reasons.append("Padrão de engulfing comprador na última vela.")
    if bool(x.bear_engulf):
        score -= 1; reasons.append("Padrão de engulfing vendedor na última vela.")
    signal = "CALL" if score >= 3 else "PUT" if score <= -3 else "WAIT"
    return signal, score, reasons

def resample_ohlc(df, minutes):
    d = df.copy()
    d["timestamp"] = pd.to_datetime(d["timestamp"], errors="coerce")
    d = d.dropna(subset=["timestamp"]).set_index("timestamp")
    agg = {"open":"first", "high":"max", "low":"min", "close":"last"}
    if "volume" in d.columns:
        agg["volume"] = "sum"
    return d.resample(f"{minutes}min").agg(agg).dropna().reset_index()

if uploaded:
    try:
        raw = pd.read_csv(uploaded)
        required = {"timestamp", "open", "high", "low", "close"}
        if not required.issubset(raw.columns):
            st.error("CSV inválido. Colunas obrigatórias: timestamp, open, high, low, close.")
            st.stop()
        raw["timestamp"] = pd.to_datetime(raw["timestamp"], errors="coerce")
        raw = raw.dropna(subset=["timestamp"]).sort_values("timestamp")
        m1 = enrich(raw)
        if len(m1) < 55:
            st.error("O ficheiro tem poucas velas. Envia pelo menos 55 registos M1.")
            st.stop()

        m5 = enrich(resample_ohlc(raw, 5))
        m15 = enrich(resample_ohlc(raw, 15))
        s1, sc1, r1 = candle_signal(m1)
        s5, sc5, r5 = candle_signal(m5) if len(m5) >= 55 else ("WAIT", 0, ["Histórico M5 insuficiente."])
        s15, sc15, r15 = candle_signal(m15) if len(m15) >= 55 else ("WAIT", 0, ["Histórico M15 insuficiente."])

        # Confluência conservadora entre timeframes
        if s5 == "CALL" and s15 == "CALL" and s1 != "PUT":
            final_signal = "CALL"
        elif s5 == "PUT" and s15 == "PUT" and s1 != "CALL":
            final_signal = "PUT"
        else:
            final_signal = "WAIT"

        st.subheader("Resultado da análise")
        a,b,c,d = st.columns(4)
        a.metric("Sinal M1", s1)
        b.metric("Sinal M5", s5)
        c.metric("Sinal M15", s15)
        d.metric("Confluência", final_signal)
        st.caption(f"Mercado selecionado: {market} · Expiração de referência: {expiry}")

        st.subheader("Gráfico M1")
        fig = go.Figure(data=[go.Candlestick(
            x=m1.timestamp, open=m1.open, high=m1.high, low=m1.low, close=m1.close,
            name="Preço"
        )])
        fig.add_trace(go.Scatter(x=m1.timestamp, y=m1.ema9, name="EMA 9"))
        fig.add_trace(go.Scatter(x=m1.timestamp, y=m1.ema21, name="EMA 21"))
        fig.add_trace(go.Scatter(x=m1.timestamp, y=m1.ema50, name="EMA 50"))
        fig.update_layout(height=520, xaxis_rangeslider_visible=False)
        st.plotly_chart(fig, use_container_width=True)

        st.subheader("Indicadores e interpretação")
        st.write({
            "Último fecho": float(m1.close.iloc[-1]),
            "RSI 14": None if pd.isna(m1.rsi14.iloc[-1]) else round(float(m1.rsi14.iloc[-1]), 2),
            "MACD": None if pd.isna(m1.macd.iloc[-1]) else round(float(m1.macd.iloc[-1]), 6),
            "ATR 14": None if pd.isna(m1.atr14.iloc[-1]) else round(float(m1.atr14.iloc[-1]), 6),
        })
        for title, reasons in [("M1",r1),("M5",r5),("M15",r15)]:
            with st.expander(f"Justificação {title}"):
                for reason in reasons:
                    st.write("• " + reason)

        # Swing levels: aproximação visual, não níveis institucionais
        st.subheader("Suportes e resistências aproximados")
        tail = m1.tail(120)
        lows = tail[(tail.low.shift(1) > tail.low) & (tail.low.shift(-1) > tail.low)].low
        highs = tail[(tail.high.shift(1) < tail.high) & (tail.high.shift(-1) < tail.high)].high
        sup = sorted(lows.tail(5).tolist())
        res = sorted(highs.tail(5).tolist())
        st.write("Suportes aproximados:", [round(v, 6) for v in sup] or "Não identificados")
        st.write("Resistências aproximadas:", [round(v, 6) for v in res] or "Não identificadas")

        st.subheader("Backtest simplificado — expiração de 5 velas M1")
        st.caption("Sinal calculado no fecho de cada vela e avaliado cinco velas depois. É um teste simplificado, não simula latência, execução, spreads nem alterações reais do payout.")
        rows = []
        start = max(55, len(m1)-1000)
        for i in range(start, len(m1)-5):
            sample = m1.iloc[:i+1]
            sig, _, _ = candle_signal(sample)
            if sig == "WAIT":
                continue
            entry = float(m1.close.iloc[i])
            exit_price = float(m1.close.iloc[i+5])
            win = (sig == "CALL" and exit_price > entry) or (sig == "PUT" and exit_price < entry)
            tie = exit_price == entry
            profit = 0.0 if tie else (payout if win else -1.0)
            rows.append({"timestamp":m1.timestamp.iloc[i], "signal":sig, "entry":entry, "exit":exit_price,
                         "result":"DRAW" if tie else "WIN" if win else "LOSS", "net_units":profit})
        bt = pd.DataFrame(rows)
        if len(bt):
            wins = int((bt.result=="WIN").sum())
            losses = int((bt.result=="LOSS").sum())
            draws = int((bt.result=="DRAW").sum())
            net = float(bt.net_units.sum())
            equity = bt.net_units.cumsum()
            dd = float((equity.cummax()-equity).max()) if len(equity) else 0
            x1,x2,x3,x4 = st.columns(4)
            x1.metric("Operações", len(bt))
            x2.metric("Vitórias", wins)
            x3.metric("Win rate", f"{wins/(wins+losses)*100:.1f}%" if wins+losses else "—")
            x4.metric("Resultado líquido", f"{net:.2f} unidades")
            st.write(f"Empates: {draws} · Perdas: {losses} · Drawdown máximo aproximado: {dd:.2f} unidades")
            st.download_button("Exportar operações do backtest (CSV)", bt.to_csv(index=False).encode(), "backtest_quotex.csv", "text/csv")
        else:
            st.info("Não foram encontrados sinais CALL/PUT suficientes para o backtest.")

        st.download_button("Exportar resumo da análise (JSON)",
            json.dumps({"market":market,"expiry":expiry,"signal_m1":s1,"signal_m5":s5,"signal_m15":s15,
                        "confluence":final_signal,"score_m1":sc1,"timestamp":str(m1.timestamp.iloc[-1])},
                       indent=2, ensure_ascii=False).encode(),
            "quotex_analysis.json", "application/json")

    except Exception as e:
        st.error(f"Não foi possível analisar o ficheiro: {e}")
else:
    st.info("Carrega um ficheiro CSV com dados OHLC M1 para iniciar a análise.")
    st.subheader("Formato de exemplo")
    sample = pd.DataFrame({
        "timestamp": pd.date_range("2026-01-01", periods=3, freq="min"),
        "open":[1.1000,1.1002,1.1001],
        "high":[1.1004,1.1003,1.1005],
        "low":[1.0998,1.0999,1.1000],
        "close":[1.1002,1.1001,1.1004],
        "volume":[100,120,110]
    })
    st.dataframe(sample, use_container_width=True)

st.divider()
st.caption("Quotex AI Analyst v0.3 · Sem ligação à Quotex · Sem execução automática · Use conta demo e validação fora da amostra.")
