import logging
from config import (
    WEIGHTS,
    RSI_OVERSOLD,
    RSI_OVERBOUGHT,
    SIGNAL_BUY_THRESHOLD,
    SIGNAL_SELL_THRESHOLD,
)

logger = logging.getLogger(__name__)


class SignalGenerator:
    def generate(self, analysis: dict) -> dict:
        symbol = analysis["symbol"]
        indicators = analysis["indicators"]
        current = analysis["current"]
        fundamentals = analysis.get("fundamentals", {})

        if not indicators:
            return {
                "symbol": symbol,
                "signal": "NEUTRO",
                "score": 0,
                "details": {},
                "current": current,
                "fundamentals": fundamentals,
            }

        scores = {}
        details = {}

        # RSI
        if "rsi" in indicators:
            rsi = indicators["rsi"]["value"]
            if rsi <= RSI_OVERSOLD:
                scores["rsi"] = 1.0  # Compra
                details["rsi"] = f"RSI={rsi} (sobrevendido - sinal de COMPRA)"
            elif rsi >= RSI_OVERBOUGHT:
                scores["rsi"] = -1.0  # Venda
                details["rsi"] = f"RSI={rsi} (sobrecomprado - sinal de VENDA)"
            else:
                normalized = (50 - rsi) / 50
                scores["rsi"] = round(normalized, 2)
                details["rsi"] = f"RSI={rsi} (neutro)"

        # MACD
        if "macd" in indicators:
            macd = indicators["macd"]
            if macd["crossover"] == "bullish":
                scores["macd"] = 1.0
                details["macd"] = "MACD cruzou acima do Signal (sinal de COMPRA)"
            elif macd["crossover"] == "bearish":
                scores["macd"] = -1.0
                details["macd"] = "MACD cruzou abaixo do Signal (sinal de VENDA)"
            else:
                hist = macd["histogram"]
                scores["macd"] = max(-1.0, min(1.0, hist / max(abs(macd["macd"]), 0.01)))
                details["macd"] = f"MACD={macd['macd']}, Signal={macd['signal']}"

        # Médias Móveis
        if "moving_avg" in indicators:
            ma = indicators["moving_avg"]
            if ma["crossover"] == "golden":
                scores["moving_avg"] = 1.0
                details["moving_avg"] = "Golden Cross - SMA20 cruzou acima da SMA50 (COMPRA)"
            elif ma["crossover"] == "death":
                scores["moving_avg"] = -1.0
                details["moving_avg"] = "Death Cross - SMA20 cruzou abaixo da SMA50 (VENDA)"
            else:
                score = 0.5 if ma["price_vs_sma20"] == "above" else -0.5
                scores["moving_avg"] = score
                details["moving_avg"] = (
                    f"Preço {'acima' if score > 0 else 'abaixo'} da SMA20 "
                    f"(SMA20={ma['sma20']}, SMA50={ma['sma50']})"
                )

        # Bollinger Bands
        if "bollinger" in indicators:
            bb = indicators["bollinger"]
            if bb["position"] == "below_lower":
                scores["bollinger"] = 1.0
                details["bollinger"] = f"Preço abaixo da Banda Inferior ({bb['lower']}) - possível COMPRA"
            elif bb["position"] == "above_upper":
                scores["bollinger"] = -1.0
                details["bollinger"] = f"Preço acima da Banda Superior ({bb['upper']}) - possível VENDA"
            else:
                scores["bollinger"] = 0.0
                details["bollinger"] = f"Preço dentro das Bandas ({bb['lower']} - {bb['upper']})"

        # Volume
        if "volume" in indicators:
            vol = indicators["volume"]
            if vol["anomaly"]:
                # Volume alto amplifica o sinal dos outros indicadores
                scores["volume"] = 0.5 if sum(scores.values()) > 0 else -0.5
                details["volume"] = f"Volume ANORMAL ({vol['ratio']}x a média)"
            else:
                scores["volume"] = 0.0
                details["volume"] = f"Volume normal ({vol['ratio']}x a média)"

        # Variação de preço
        if "price_change" in indicators:
            pc = indicators["price_change"]
            if pc["significant"]:
                direction = 1.0 if pc["change_pct"] > 0 else -1.0
                scores["price_change"] = -direction * 0.5  # Contra-tendência
                details["price_change"] = f"Variação significativa: {pc['change_pct']:+.2f}%"
            else:
                scores["price_change"] = 0.0
                details["price_change"] = f"Variação: {pc['change_pct']:+.2f}%"

        # Calcular score final ponderado
        final_score = 0
        for key, score in scores.items():
            weight = WEIGHTS.get(key, 0)
            final_score += score * weight

        final_score = max(-100, min(100, final_score))

        if final_score >= SIGNAL_BUY_THRESHOLD:
            signal = "COMPRA"
        elif final_score <= SIGNAL_SELL_THRESHOLD:
            signal = "VENDA"
        else:
            signal = "NEUTRO"

        result = {
            "symbol": symbol,
            "signal": signal,
            "score": round(final_score, 1),
            "details": details,
            "current": current,
            "fundamentals": fundamentals,
            "indicators_raw": indicators,
        }

        logger.info(
            "%s: Score=%.1f Signal=%s Price=%.2f Change=%.2f%%",
            symbol, final_score, signal,
            current["price"], current.get("change_pct", 0),
        )

        return result
