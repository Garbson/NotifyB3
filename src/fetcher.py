import logging
import requests
import pandas as pd
from config import BRAPI_TOKEN, BRAPI_BASE_URL, HISTORY_RANGE, HISTORY_INTERVAL

logger = logging.getLogger(__name__)


class BrapiClient:
    def __init__(self):
        self.base_url = BRAPI_BASE_URL
        self.token = BRAPI_TOKEN
        self.session = requests.Session()
        if self.token:
            self.session.headers["Authorization"] = f"Bearer {self.token}"

    def get_quotes(self, tickers: list[str]) -> list[dict]:
        all_results = []
        for ticker in tickers:
            result = self._fetch_ticker(ticker)
            if result:
                all_results.append(result)
        return all_results

    def _fetch_ticker(self, ticker: str) -> dict | None:
        url = f"{self.base_url}/quote/{ticker}"
        params = {
            "range": HISTORY_RANGE,
            "interval": HISTORY_INTERVAL,
        }
        if self.token:
            params["token"] = self.token

        # Tentar com dados fundamentalistas primeiro
        params_full = {**params, "fundamental": "true", "modules": "financialData"}
        try:
            resp = self.session.get(url, params=params_full, timeout=30)
            resp.raise_for_status()
            results = resp.json().get("results", [])
            if results:
                return results[0]
        except requests.RequestException:
            pass

        # Fallback sem modules (alguns tickers não suportam)
        try:
            resp = self.session.get(url, params=params, timeout=30)
            resp.raise_for_status()
            results = resp.json().get("results", [])
            if results:
                return results[0]
        except requests.RequestException as e:
            logger.error("Erro ao buscar %s: %s", ticker, e)

        return None

    def parse_stock_data(self, raw: dict) -> dict:
        symbol = raw.get("symbol", "")
        historical = raw.get("historicalDataPrice", [])

        if not historical:
            logger.warning("Sem dados históricos para %s", symbol)
            return {"symbol": symbol, "df": pd.DataFrame(), "current": raw}

        df = pd.DataFrame(historical)
        df["date"] = pd.to_datetime(df["date"], unit="s")
        df = df.sort_values("date").reset_index(drop=True)

        # Dados fundamentalistas
        pe = raw.get("priceEarnings")
        eps = raw.get("earningsPerShare")
        market_cap = raw.get("marketCap")
        financials = raw.get("financialData", {}) or {}

        fundamentals = {
            "pe": pe,
            "eps": eps,
            "market_cap": market_cap,
            "market_cap_fmt": self._format_market_cap(market_cap),
            "dividend_yield": financials.get("dividendYield"),
            "profit_margin": financials.get("profitMargins"),
            "revenue_growth": financials.get("revenueGrowth"),
            "ebitda_margin": financials.get("ebitdaMargins"),
        }

        return {
            "symbol": symbol,
            "df": df,
            "current": {
                "price": raw.get("regularMarketPrice", 0),
                "change_pct": raw.get("regularMarketChangePercent", 0),
                "volume": raw.get("regularMarketVolume", 0),
                "day_high": raw.get("regularMarketDayHigh", 0),
                "day_low": raw.get("regularMarketDayLow", 0),
                "prev_close": raw.get("regularMarketPreviousClose", 0),
                "name": raw.get("shortName", symbol),
            },
            "fundamentals": fundamentals,
        }

    @staticmethod
    def _format_market_cap(value) -> str:
        if not value:
            return "N/A"
        if value >= 1_000_000_000_000:
            return f"{value / 1_000_000_000_000:.1f}T"
        if value >= 1_000_000_000:
            return f"{value / 1_000_000_000:.1f}B"
        if value >= 1_000_000:
            return f"{value / 1_000_000:.1f}M"
        return str(value)

    def fetch_all(self, tickers: list[str]) -> list[dict]:
        raw_results = self.get_quotes(tickers)
        parsed = []
        for raw in raw_results:
            stock = self.parse_stock_data(raw)
            if not stock["df"].empty:
                parsed.append(stock)
            else:
                logger.warning("Ignorando %s - sem dados suficientes", stock["symbol"])
        return parsed
