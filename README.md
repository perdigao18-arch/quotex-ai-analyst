# Quotex AI Analyst v0.3

Aplicação experimental em Streamlit para analisar dados OHLC enviados pelo utilizador.

## Funcionalidades
- Upload de CSV M1 (`timestamp, open, high, low, close`; `volume` opcional).
- Indicadores EMA 9/21/50, RSI 14, MACD e ATR 14.
- Leitura experimental de padrões engulfing.
- Agregação M1 para M5 e M15 e regra conservadora de confluência CALL/PUT/WAIT.
- Visualização de velas e médias móveis.
- Identificação aproximada de suportes e resistências por swings.
- Backtest simplificado com expiração de cinco velas M1 e exportação CSV.
- Exportação do resumo em JSON.

## Instalação local
Requer Python 3.10 ou superior.

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Publicar no Streamlit Community Cloud
1. Carregue `app.py`, `requirements.txt` e `README.md` para a raiz de um repositório GitHub.
2. Aceda a https://share.streamlit.io e ligue a conta GitHub.
3. Escolha o repositório e o ficheiro principal `app.py`.
4. Publique a aplicação.

## Formato do CSV
Colunas obrigatórias: `timestamp, open, high, low, close`.
A coluna `volume` é opcional. Os timestamps devem ser reconhecíveis pelo pandas.

## Limitações importantes
- Não existe ligação direta nem API integrada com a Quotex.
- Não há preços em streaming ou execução automática.
- A análise depende exclusivamente dos dados carregados.
- O backtest é simplificado e não simula latência, spreads, slippage, payout variável ou condições OTC reais.
- Os sinais não são probabilidades nem garantias de acerto. Teste em conta demo e valide em dados fora da amostra antes de qualquer decisão financeira.
