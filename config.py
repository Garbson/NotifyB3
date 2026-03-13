import os
import json
from dotenv import load_dotenv

load_dotenv()

# brapi.dev
BRAPI_TOKEN = os.getenv("BRAPI_TOKEN", "")
BRAPI_BASE_URL = "https://brapi.dev/api"

# Email SMTP
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
NOTIFY_EMAIL = os.getenv("NOTIFY_EMAIL", "")

# Thresholds para indicadores
RSI_OVERSOLD = 30
RSI_OVERBOUGHT = 70
VOLUME_ANOMALY_FACTOR = 2.0
PRICE_CHANGE_ALERT_PCT = 3.0

# Pesos dos indicadores para o score final (-100 a +100)
WEIGHTS = {
    "rsi": 25,
    "macd": 25,
    "moving_avg": 20,
    "bollinger": 15,
    "volume": 10,
    "price_change": 5,
}

# Score mínimo para gerar alerta
SIGNAL_BUY_THRESHOLD = 50
SIGNAL_SELL_THRESHOLD = -50

# Dados históricos
HISTORY_RANGE = "3mo"
HISTORY_INTERVAL = "1d"


def load_watchlist(path="watchlist.json"):
    base_dir = os.path.dirname(os.path.abspath(__file__))
    filepath = os.path.join(base_dir, path)
    with open(filepath) as f:
        return json.load(f)
