import logging
import pandas as pd
import ta

logger = logging.getLogger(__name__)


class TechnicalAnalyzer:
    def analyze(self, stock_data: dict) -> dict:
        symbol = stock_data["symbol"]
        df = stock_data["df"]
        current = stock_data["current"]
        fundamentals = stock_data.get("fundamentals", {})

        if len(df) < 20:
            logger.warning("%s: dados insuficientes (%d candles)", symbol, len(df))
            return {"symbol": symbol, "indicators": {}, "current": current, "fundamentals": fundamentals}

        indicators = {}
        indicators["rsi"] = self._calc_rsi(df)
        indicators["macd"] = self._calc_macd(df)
        indicators["moving_avg"] = self._calc_moving_averages(df)
        indicators["bollinger"] = self._calc_bollinger(df, current["price"])
        indicators["volume"] = self._calc_volume(df, current["volume"])
        indicators["price_change"] = self._calc_price_change(current)

        return {
            "symbol": symbol,
            "indicators": indicators,
            "current": current,
            "fundamentals": fundamentals,
        }

    def _calc_rsi(self, df: pd.DataFrame) -> dict:
        rsi_series = ta.momentum.rsi(df["close"], window=14)
        rsi_value = rsi_series.iloc[-1] if not rsi_series.empty else 50.0

        if pd.isna(rsi_value):
            rsi_value = 50.0

        return {"value": round(rsi_value, 2)}

    def _calc_macd(self, df: pd.DataFrame) -> dict:
        macd_line = ta.trend.macd(df["close"])
        macd_signal = ta.trend.macd_signal(df["close"])

        if macd_line.empty or macd_signal.empty:
            return {"macd": 0, "signal": 0, "histogram": 0, "crossover": "none"}

        macd_val = macd_line.iloc[-1]
        signal_val = macd_signal.iloc[-1]

        if pd.isna(macd_val) or pd.isna(signal_val):
            return {"macd": 0, "signal": 0, "histogram": 0, "crossover": "none"}

        histogram = macd_val - signal_val

        # Detectar cruzamento
        crossover = "none"
        if len(macd_line) >= 2 and len(macd_signal) >= 2:
            prev_macd = macd_line.iloc[-2]
            prev_signal = macd_signal.iloc[-2]
            if not (pd.isna(prev_macd) or pd.isna(prev_signal)):
                if prev_macd <= prev_signal and macd_val > signal_val:
                    crossover = "bullish"
                elif prev_macd >= prev_signal and macd_val < signal_val:
                    crossover = "bearish"

        return {
            "macd": round(macd_val, 4),
            "signal": round(signal_val, 4),
            "histogram": round(histogram, 4),
            "crossover": crossover,
        }

    def _calc_moving_averages(self, df: pd.DataFrame) -> dict:
        sma20 = df["close"].rolling(window=20).mean()
        sma50 = df["close"].rolling(window=min(50, len(df))).mean()

        sma20_val = sma20.iloc[-1] if not sma20.empty and not pd.isna(sma20.iloc[-1]) else 0
        sma50_val = sma50.iloc[-1] if not sma50.empty and not pd.isna(sma50.iloc[-1]) else 0

        price = df["close"].iloc[-1]

        # Golden cross / Death cross
        crossover = "none"
        if sma20_val > 0 and sma50_val > 0:
            if len(sma20) >= 2 and len(sma50) >= 2:
                prev_sma20 = sma20.iloc[-2] if not pd.isna(sma20.iloc[-2]) else 0
                prev_sma50 = sma50.iloc[-2] if not pd.isna(sma50.iloc[-2]) else 0
                if prev_sma20 > 0 and prev_sma50 > 0:
                    if prev_sma20 <= prev_sma50 and sma20_val > sma50_val:
                        crossover = "golden"
                    elif prev_sma20 >= prev_sma50 and sma20_val < sma50_val:
                        crossover = "death"

        return {
            "sma20": round(sma20_val, 2),
            "sma50": round(sma50_val, 2),
            "price_vs_sma20": "above" if price > sma20_val else "below",
            "crossover": crossover,
        }

    def _calc_bollinger(self, df: pd.DataFrame, current_price: float) -> dict:
        bb = ta.volatility.BollingerBands(df["close"], window=20, window_dev=2)
        upper = bb.bollinger_hband().iloc[-1]
        lower = bb.bollinger_lband().iloc[-1]
        middle = bb.bollinger_mavg().iloc[-1]

        if pd.isna(upper) or pd.isna(lower):
            return {"upper": 0, "lower": 0, "middle": 0, "position": "middle"}

        if current_price >= upper:
            position = "above_upper"
        elif current_price <= lower:
            position = "below_lower"
        else:
            position = "middle"

        return {
            "upper": round(upper, 2),
            "lower": round(lower, 2),
            "middle": round(middle, 2),
            "position": position,
        }

    def _calc_volume(self, df: pd.DataFrame, current_volume: int) -> dict:
        avg_volume = df["volume"].rolling(window=20).mean().iloc[-1]

        if pd.isna(avg_volume) or avg_volume == 0:
            return {"avg_20d": 0, "current": current_volume, "ratio": 1.0, "anomaly": False}

        ratio = current_volume / avg_volume

        return {
            "avg_20d": int(avg_volume),
            "current": current_volume,
            "ratio": round(ratio, 2),
            "anomaly": ratio >= 2.0,
        }

    def _calc_price_change(self, current: dict) -> dict:
        change_pct = current.get("change_pct", 0) or 0
        return {
            "change_pct": round(change_pct, 2),
            "significant": abs(change_pct) >= 3.0,
        }
