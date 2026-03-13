import logging
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from jinja2 import Environment
from config import SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, NOTIFY_EMAIL

logger = logging.getLogger(__name__)

EMAIL_TEMPLATE = """
<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<style>
  * { box-sizing: border-box; }
  body { margin: 0; padding: 0; background: #f4f4f7; font-family: -apple-system, Arial, sans-serif; -webkit-text-size-adjust: 100%; }
  .wrapper { width: 100%; padding: 12px; }
  .container { max-width: 480px; margin: 0 auto; background: #ffffff; border-radius: 12px; overflow: hidden; }
  .header { padding: 16px; text-align: center; color: #ffffff; }
  .header-buy { background: #00b894; }
  .header-sell { background: #d63031; }
  .header-emoji { font-size: 28px; }
  .header-title { font-size: 18px; font-weight: 700; margin: 4px 0 0; }
  .body-content { padding: 16px; }
  .stock-name { font-size: 14px; color: #636e72; margin: 0; }
  .stock-ticker { font-size: 20px; font-weight: 700; color: #2d3436; margin: 2px 0 8px; }
  .price-row { display: flex; align-items: baseline; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
  .price { font-size: 28px; font-weight: 700; }
  .change { font-size: 14px; font-weight: 600; padding: 2px 8px; border-radius: 6px; }
  .up { color: #00b894; }
  .up-bg { background: #e8f8f5; color: #00b894; }
  .down { color: #d63031; }
  .down-bg { background: #fef0ef; color: #d63031; }
  .score-label { font-size: 13px; color: #636e72; margin-bottom: 4px; }
  .score-bar-bg { background: #eee; border-radius: 8px; height: 10px; width: 100%; overflow: hidden; margin-bottom: 16px; }
  .score-bar-fill { height: 100%; border-radius: 8px; }
  .divider { border: none; border-top: 1px solid #f0f0f0; margin: 0; }
  .indicator-item { padding: 10px 0; border-bottom: 1px solid #f5f5f5; }
  .indicator-item:last-child { border-bottom: none; }
  .ind-name { font-size: 11px; font-weight: 700; color: #b2bec3; text-transform: uppercase; letter-spacing: 0.5px; }
  .ind-value { font-size: 13px; color: #2d3436; margin-top: 2px; word-wrap: break-word; overflow-wrap: break-word; }
  .footer { padding: 12px 16px; background: #f8f9fa; text-align: center; font-size: 10px; color: #b2bec3; line-height: 1.5; }
</style>
</head>
<body>
<div class="wrapper">
<div class="container">
  <div class="header {{ 'header-buy' if signal == 'COMPRA' else 'header-sell' }}">
    <div class="header-emoji">{{ '📈' if signal == 'COMPRA' else '📉' }}</div>
    <div class="header-title">SINAL DE {{ signal }}</div>
  </div>

  <div class="body-content">
    <p class="stock-name">{{ name }}</p>
    <p class="stock-ticker">{{ symbol }}</p>

    <div class="price-row">
      <span class="price {{ 'up' if change_pct > 0 else 'down' }}">R$ {{ "%.2f"|format(price) }}</span>
      <span class="change {{ 'up-bg' if change_pct > 0 else 'down-bg' }}">{{ "%+.2f"|format(change_pct) }}%</span>
    </div>

    <div class="score-label">Score: <strong>{{ score }}</strong> / 100</div>
    <div class="score-bar-bg">
      <div class="score-bar-fill {{ 'header-buy' if signal == 'COMPRA' else 'header-sell' }}"
           style="width: {{ [abs(score), 100]|min }}%;"></div>
    </div>

    <hr class="divider">

    {% for ind_name, detail in details.items() %}
    <div class="indicator-item">
      <div class="ind-name">{{ ind_name|upper }}</div>
      <div class="ind-value">{{ detail }}</div>
    </div>
    {% endfor %}
  </div>

  <div class="footer">
    <strong>AVISO:</strong> Alerta automatico baseado em indicadores tecnicos. NAO e recomendacao de investimento.<br>
    NotifyB3 &bull; {{ timestamp }}
  </div>
</div>
</div>
</body>
</html>
"""

DAILY_REPORT_TEMPLATE = """
<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<style>
  * { box-sizing: border-box; }
  body { margin: 0; padding: 0; background: #f4f4f7; font-family: -apple-system, Arial, sans-serif; -webkit-text-size-adjust: 100%; }
  .wrapper { width: 100%; padding: 12px; }
  .container { max-width: 480px; margin: 0 auto; background: #ffffff; border-radius: 12px; overflow: hidden; }
  .header { background: linear-gradient(135deg, #0984e3, #6c5ce7); color: #ffffff; padding: 16px; text-align: center; }
  .header h1 { margin: 0; font-size: 18px; font-weight: 700; }
  .header .date { font-size: 13px; opacity: 0.85; margin-top: 4px; }
  .stock-card { padding: 14px 16px; border-bottom: 1px solid #f0f0f0; }
  .stock-card:last-of-type { border-bottom: none; }
  .card-top { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 4px; }
  .card-ticker { font-size: 16px; font-weight: 700; color: #2d3436; }
  .card-name { font-size: 11px; color: #b2bec3; display: block; }
  .badge { padding: 3px 10px; border-radius: 10px; font-size: 10px; font-weight: 700; display: inline-block; }
  .badge-compra { background: #00b894; color: #fff; }
  .badge-venda { background: #d63031; color: #fff; }
  .badge-neutro { background: #eee; color: #636e72; }
  .card-prices { display: flex; align-items: baseline; gap: 8px; margin: 6px 0; flex-wrap: wrap; }
  .card-price { font-size: 20px; font-weight: 700; color: #2d3436; }
  .card-change { font-size: 12px; font-weight: 600; padding: 1px 6px; border-radius: 4px; }
  .up { color: #00b894; }
  .up-bg { background: #e8f8f5; color: #00b894; }
  .down { color: #d63031; }
  .down-bg { background: #fef0ef; color: #d63031; }
  .card-score { font-size: 11px; color: #636e72; }
  .card-details { font-size: 11px; color: #636e72; margin-top: 6px; line-height: 1.6; word-wrap: break-word; overflow-wrap: break-word; }
  .card-fundamentos { font-size: 11px; color: #0984e3; margin-top: 4px; }
  .footer { padding: 12px 16px; background: #f8f9fa; text-align: center; font-size: 10px; color: #b2bec3; line-height: 1.5; }
</style>
</head>
<body>
<div class="wrapper">
<div class="container">
  <div class="header">
    <h1>📊 Relatorio Diario</h1>
    <div class="date">{{ date }}</div>
  </div>

  {% for s in signals %}
  <div class="stock-card">
    <div class="card-top">
      <div>
        <span class="card-ticker">{{ s.symbol }}</span>
        <span class="card-name">{{ s.current.name }}</span>
      </div>
      <span class="badge badge-{{ s.signal|lower }}">{{ s.signal }}</span>
    </div>

    <div class="card-prices">
      <span class="card-price">R$ {{ "%.2f"|format(s.current.price) }}</span>
      <span class="card-change {{ 'up-bg' if s.current.change_pct > 0 else 'down-bg' }}">{{ "%+.2f"|format(s.current.change_pct) }}%</span>
    </div>

    <div class="card-score">Score: <strong>{{ s.score }}</strong></div>

    <div class="card-details">
      {% for name, detail in s.details.items() %}
      <strong>{{ name|upper }}:</strong> {{ detail }}<br>
      {% endfor %}
    </div>

    {% if s.fundamentals and s.fundamentals.pe %}
    <div class="card-fundamentos">
      📊
      {% if s.fundamentals.pe %}P/L: {{ "%.1f"|format(s.fundamentals.pe) }}{% endif %}
      {% if s.fundamentals.eps %} &bull; LPA: R${{ "%.2f"|format(s.fundamentals.eps) }}{% endif %}
      {% if s.fundamentals.dividend_yield %} &bull; DY: {{ "%.2f"|format(s.fundamentals.dividend_yield) }}%{% endif %}
      {% if s.fundamentals.market_cap %} &bull; Mkt: R${{ s.fundamentals.market_cap_fmt }}{% endif %}
    </div>
    {% endif %}
  </div>
  {% endfor %}

  <div class="footer">
    <strong>AVISO:</strong> Relatorio automatico baseado em indicadores tecnicos e fundamentalistas. NAO e recomendacao de investimento.<br>
    NotifyB3 &bull; {{ timestamp }}
  </div>
</div>
</div>
</body>
</html>
"""


class EmailNotifier:
    def __init__(self):
        env = Environment()
        env.globals["abs"] = abs
        self.template = env.from_string(EMAIL_TEMPLATE)
        self.daily_template = env.from_string(DAILY_REPORT_TEMPLATE)

    def send_alert(self, signal_data: dict) -> bool:
        if not all([SMTP_USER, SMTP_PASSWORD, NOTIFY_EMAIL]):
            logger.error("Configuração de email incompleta. Verifique o .env")
            return False

        signal = signal_data["signal"]
        symbol = signal_data["symbol"]
        current = signal_data["current"]

        subject = f"{'📈' if signal == 'COMPRA' else '📉'} NotifyB3: {signal} - {symbol} (R$ {current['price']:.2f})"

        html = self.template.render(
            signal=signal,
            symbol=symbol,
            name=current.get("name", symbol),
            price=current["price"],
            change_pct=current.get("change_pct", 0),
            score=signal_data["score"],
            details=signal_data["details"],
            timestamp=datetime.now().strftime("%d/%m/%Y %H:%M"),
        )

        recipients = [e.strip() for e in NOTIFY_EMAIL.split(",") if e.strip()]

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = SMTP_USER
        msg["To"] = ", ".join(recipients)
        msg.attach(MIMEText(html, "html"))

        try:
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
                server.starttls()
                server.login(SMTP_USER, SMTP_PASSWORD)
                server.sendmail(SMTP_USER, recipients, msg.as_string())
            logger.info("Email enviado: %s para %s", subject, ", ".join(recipients))
            return True
        except smtplib.SMTPException as e:
            logger.error("Erro ao enviar email: %s", e)
            return False

    def send_summary(self, all_signals: list[dict]) -> bool:
        alerts = [s for s in all_signals if s["signal"] != "NEUTRO"]
        if not alerts:
            logger.info("Nenhum alerta para enviar.")
            return True

        for signal_data in alerts:
            self.send_alert(signal_data)

        return True

    def send_daily_report(self, all_signals: list[dict]) -> bool:
        if not all([SMTP_USER, SMTP_PASSWORD, NOTIFY_EMAIL]):
            logger.error("Configuração de email incompleta. Verifique o .env")
            return False

        html = self.daily_template.render(
            signals=all_signals,
            timestamp=datetime.now().strftime("%d/%m/%Y %H:%M"),
            date=datetime.now().strftime("%d/%m/%Y"),
        )

        recipients = [e.strip() for e in NOTIFY_EMAIL.split(",") if e.strip()]
        subject = f"📊 NotifyB3 - Relatório Diário ({datetime.now().strftime('%d/%m/%Y')})"

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = SMTP_USER
        msg["To"] = ", ".join(recipients)
        msg.attach(MIMEText(html, "html"))

        try:
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
                server.starttls()
                server.login(SMTP_USER, SMTP_PASSWORD)
                server.sendmail(SMTP_USER, recipients, msg.as_string())
            logger.info("Relatório diário enviado para %s", ", ".join(recipients))
            return True
        except smtplib.SMTPException as e:
            logger.error("Erro ao enviar relatório diário: %s", e)
            return False
