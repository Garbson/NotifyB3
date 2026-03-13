import logging
import pandas as pd
import ta
from src.fetcher import BrapiClient
from config import (
    load_watchlist,
    RSI_OVERSOLD,
    RSI_OVERBOUGHT,
    SIGNAL_BUY_THRESHOLD,
    SIGNAL_SELL_THRESHOLD,
    WEIGHTS,
)

logger = logging.getLogger(__name__)


class Backtester:
    def run(self, test_mode=False):
        watchlist = load_watchlist()
        tickers = watchlist["tickers"]

        fetcher = BrapiClient()
        raw_results = fetcher.get_quotes(tickers)

        logger.info("=" * 60)
        logger.info("BACKTESTING - Simulando estratégia com dados históricos")
        logger.info("=" * 60)

        for raw in raw_results:
            symbol = raw.get("symbol", "")
            historical = raw.get("historicalDataPrice", [])

            if not historical or len(historical) < 30:
                logger.warning("%s: dados insuficientes para backtest", symbol)
                continue

            df = pd.DataFrame(historical)
            df["date"] = pd.to_datetime(df["date"], unit="s")
            df = df.sort_values("date").reset_index(drop=True)

            self._backtest_stock(symbol, df)

    def _backtest_stock(self, symbol: str, df: pd.DataFrame):
        logger.info("-" * 60)
        logger.info("Backtesting: %s (%d dias de dados)", symbol, len(df))

        # Calcular indicadores para todo o período
        df["rsi"] = ta.momentum.rsi(df["close"], window=14)
        df["macd"] = ta.trend.macd(df["close"])
        df["macd_signal"] = ta.trend.macd_signal(df["close"])
        df["sma20"] = df["close"].rolling(window=20).mean()
        df["sma50"] = df["close"].rolling(window=min(50, len(df))).mean()

        bb = ta.volatility.BollingerBands(df["close"], window=20, window_dev=2)
        df["bb_upper"] = bb.bollinger_hband()
        df["bb_lower"] = bb.bollinger_lband()
        df["vol_avg20"] = df["volume"].rolling(window=20).mean()

        # Simular operações a partir do dia 50 (para ter indicadores estáveis)
        start_idx = min(50, len(df) - 1)
        trades = []
        position = None  # None = sem posição, dict = posição aberta

        for i in range(start_idx, len(df)):
            row = df.iloc[i]
            prev = df.iloc[i - 1]

            if pd.isna(row["rsi"]) or pd.isna(row["macd"]):
                continue

            score = self._calc_score(row, prev)

            # Se não tem posição e sinal de COMPRA
            if position is None and score >= SIGNAL_BUY_THRESHOLD:
                position = {
                    "buy_date": row["date"],
                    "buy_price": row["close"],
                    "buy_score": score,
                }

            # Se tem posição e sinal de VENDA
            elif position is not None and score <= SIGNAL_SELL_THRESHOLD:
                profit_pct = ((row["close"] - position["buy_price"]) / position["buy_price"]) * 100
                trades.append({
                    "buy_date": position["buy_date"].strftime("%d/%m"),
                    "buy_price": position["buy_price"],
                    "sell_date": row["date"].strftime("%d/%m"),
                    "sell_price": row["close"],
                    "profit_pct": profit_pct,
                    "days_held": (row["date"] - position["buy_date"]).days,
                })
                position = None

        # Fechar posição aberta no último dia
        if position is not None:
            last = df.iloc[-1]
            profit_pct = ((last["close"] - position["buy_price"]) / position["buy_price"]) * 100
            trades.append({
                "buy_date": position["buy_date"].strftime("%d/%m"),
                "buy_price": position["buy_price"],
                "sell_date": last["date"].strftime("%d/%m") + " (aberta)",
                "sell_price": last["close"],
                "profit_pct": profit_pct,
                "days_held": (last["date"] - position["buy_date"]).days,
            })

        # Relatório
        self._print_report(symbol, df, trades)

    def _calc_score(self, row, prev) -> float:
        scores = {}

        # RSI
        rsi = row["rsi"]
        if rsi <= RSI_OVERSOLD:
            scores["rsi"] = 1.0
        elif rsi >= RSI_OVERBOUGHT:
            scores["rsi"] = -1.0
        else:
            scores["rsi"] = (50 - rsi) / 50

        # MACD crossover
        if not pd.isna(prev["macd"]) and not pd.isna(prev["macd_signal"]):
            if prev["macd"] <= prev["macd_signal"] and row["macd"] > row["macd_signal"]:
                scores["macd"] = 1.0
            elif prev["macd"] >= prev["macd_signal"] and row["macd"] < row["macd_signal"]:
                scores["macd"] = -1.0
            else:
                hist = row["macd"] - row["macd_signal"]
                scores["macd"] = max(-1.0, min(1.0, hist / max(abs(row["macd"]), 0.01)))
        else:
            scores["macd"] = 0.0

        # Moving averages
        if not pd.isna(row["sma20"]) and not pd.isna(row["sma50"]):
            if not pd.isna(prev["sma20"]) and not pd.isna(prev["sma50"]):
                if prev["sma20"] <= prev["sma50"] and row["sma20"] > row["sma50"]:
                    scores["moving_avg"] = 1.0
                elif prev["sma20"] >= prev["sma50"] and row["sma20"] < row["sma50"]:
                    scores["moving_avg"] = -1.0
                else:
                    scores["moving_avg"] = 0.5 if row["close"] > row["sma20"] else -0.5
            else:
                scores["moving_avg"] = 0.0
        else:
            scores["moving_avg"] = 0.0

        # Bollinger
        if not pd.isna(row["bb_upper"]) and not pd.isna(row["bb_lower"]):
            if row["close"] <= row["bb_lower"]:
                scores["bollinger"] = 1.0
            elif row["close"] >= row["bb_upper"]:
                scores["bollinger"] = -1.0
            else:
                scores["bollinger"] = 0.0
        else:
            scores["bollinger"] = 0.0

        # Volume
        if not pd.isna(row["vol_avg20"]) and row["vol_avg20"] > 0:
            ratio = row["volume"] / row["vol_avg20"]
            if ratio >= 2.0:
                scores["volume"] = 0.5 if sum(scores.values()) > 0 else -0.5
            else:
                scores["volume"] = 0.0
        else:
            scores["volume"] = 0.0

        # Price change
        if not pd.isna(prev["close"]) and prev["close"] > 0:
            change = ((row["close"] - prev["close"]) / prev["close"]) * 100
            if abs(change) >= 3.0:
                scores["price_change"] = -0.5 if change > 0 else 0.5
            else:
                scores["price_change"] = 0.0
        else:
            scores["price_change"] = 0.0

        final = sum(scores.get(k, 0) * WEIGHTS.get(k, 0) for k in WEIGHTS)
        return max(-100, min(100, final))

    def _print_report(self, symbol: str, df: pd.DataFrame, trades: list):
        first_price = df.iloc[0]["close"]
        last_price = df.iloc[-1]["close"]
        buy_hold_return = ((last_price - first_price) / first_price) * 100

        logger.info("")
        logger.info("  📊 %s - Resultado do Backtesting", symbol)
        logger.info("  Período: %s a %s",
                     df.iloc[0]["date"].strftime("%d/%m/%Y"),
                     df.iloc[-1]["date"].strftime("%d/%m/%Y"))
        logger.info("  Preço inicial: R$ %.2f → Final: R$ %.2f", first_price, last_price)
        logger.info("")

        if not trades:
            logger.info("  Nenhuma operação seria realizada no período.")
            logger.info("  Buy & Hold: %+.2f%%", buy_hold_return)
            return

        logger.info("  Operações que teriam sido feitas:")
        total_return = 0
        wins = 0
        for i, t in enumerate(trades, 1):
            emoji = "✅" if t["profit_pct"] > 0 else "❌"
            logger.info(
                "    %s #%d: Compra %s R$%.2f → Venda %s R$%.2f | %+.2f%% (%d dias)",
                emoji, i, t["buy_date"], t["buy_price"],
                t["sell_date"], t["sell_price"],
                t["profit_pct"], t["days_held"],
            )
            total_return += t["profit_pct"]
            if t["profit_pct"] > 0:
                wins += 1

        win_rate = (wins / len(trades)) * 100 if trades else 0
        logger.info("")
        logger.info("  📈 RESUMO:")
        logger.info("    Total de operações: %d", len(trades))
        logger.info("    Taxa de acerto: %.0f%% (%d/%d)", win_rate, wins, len(trades))
        logger.info("    Retorno da estratégia: %+.2f%%", total_return)
        logger.info("    Retorno Buy & Hold: %+.2f%%", buy_hold_return)
        if total_return > buy_hold_return:
            logger.info("    🏆 Estratégia SUPEROU buy & hold em %.2f p.p.", total_return - buy_hold_return)
        else:
            logger.info("    ⚠️  Buy & Hold foi melhor em %.2f p.p.", buy_hold_return - total_return)
