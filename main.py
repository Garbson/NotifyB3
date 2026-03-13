#!/usr/bin/env python3
import sys
import os
import argparse
import logging
import time

# Adicionar diretório raiz ao path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import schedule
from config import load_watchlist
from src.fetcher import BrapiClient
from src.analyzer import TechnicalAnalyzer
from src.signals import SignalGenerator
from src.notifier import EmailNotifier

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("NotifyB3")


def _fetch_and_analyze():
    watchlist = load_watchlist()
    tickers = watchlist["tickers"]
    logger.info("Monitorando: %s", ", ".join(tickers))

    fetcher = BrapiClient()
    analyzer = TechnicalAnalyzer()
    signal_gen = SignalGenerator()

    stocks = fetcher.fetch_all(tickers)
    if not stocks:
        logger.warning("Nenhum dado retornado da API.")
        return []

    logger.info("Dados recebidos para %d ações", len(stocks))

    all_signals = []
    for stock in stocks:
        analysis = analyzer.analyze(stock)
        signal = signal_gen.generate(analysis)
        all_signals.append(signal)

    return all_signals


def _print_summary(all_signals):
    logger.info("-" * 50)
    logger.info("RESUMO:")
    for s in all_signals:
        emoji = {"COMPRA": "🟢", "VENDA": "🔴", "NEUTRO": "⚪"}.get(s["signal"], "⚪")
        logger.info(
            "  %s %s: %s (Score: %.1f) - R$ %.2f (%+.2f%%)",
            emoji, s["symbol"], s["signal"], s["score"],
            s["current"]["price"], s["current"].get("change_pct", 0),
        )
        fund = s.get("fundamentals", {})
        if fund and fund.get("pe"):
            parts = []
            if fund.get("pe"):
                parts.append(f"P/L={fund['pe']:.1f}")
            if fund.get("eps"):
                parts.append(f"LPA=R${fund['eps']:.2f}")
            if fund.get("dividend_yield"):
                parts.append(f"DY={fund['dividend_yield']:.2f}%")
            if parts:
                logger.info("    📊 Fundamentos: %s", " | ".join(parts))
        if s["signal"] != "NEUTRO":
            for indicator, detail in s["details"].items():
                logger.info("    → %s: %s", indicator, detail)


def run_analysis(test_mode=False):
    logger.info("=" * 50)
    logger.info("Iniciando ciclo de análise...")

    all_signals = _fetch_and_analyze()
    if not all_signals:
        return

    notifier = EmailNotifier()
    _print_summary(all_signals)

    # Enviar alertas individuais para sinais fortes
    alerts = [s for s in all_signals if s["signal"] != "NEUTRO"]
    if alerts:
        logger.info("-" * 50)
        if test_mode:
            logger.info("MODO TESTE: %d alerta(s) detectado(s), email NÃO enviado.", len(alerts))
            for a in alerts:
                logger.info("  [TESTE] Enviaria alerta de %s para %s", a["signal"], a["symbol"])
        else:
            logger.info("Enviando %d alerta(s) por email...", len(alerts))
            notifier.send_summary(all_signals)
    else:
        logger.info("Nenhum sinal forte detectado neste ciclo.")

    logger.info("Ciclo de análise concluído.")
    logger.info("=" * 50)


def run_daily_report(test_mode=False):
    logger.info("=" * 50)
    logger.info("Gerando relatório diário...")

    all_signals = _fetch_and_analyze()
    if not all_signals:
        return

    _print_summary(all_signals)

    notifier = EmailNotifier()
    if test_mode:
        logger.info("MODO TESTE: relatório diário NÃO enviado.")
    else:
        notifier.send_daily_report(all_signals)

    logger.info("Relatório diário concluído.")
    logger.info("=" * 50)


def main():
    parser = argparse.ArgumentParser(
        description="NotifyB3 - Agente de monitoramento da B3"
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="Modo teste: analisa sem enviar emails",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Executa apenas um ciclo e encerra",
    )
    parser.add_argument(
        "--report",
        action="store_true",
        help="Envia relatório diário por email",
    )
    parser.add_argument(
        "--backtest",
        action="store_true",
        help="Executa backtesting com dados históricos",
    )
    args = parser.parse_args()

    logger.info("NotifyB3 iniciado!")

    if args.backtest:
        from src.backtester import Backtester
        bt = Backtester()
        bt.run(test_mode=args.test)
        return

    if args.report:
        run_daily_report(test_mode=args.test)
        return

    if args.once or args.test:
        run_analysis(test_mode=args.test)
        return

    # Modo contínuo com scheduler
    watchlist = load_watchlist()
    interval = watchlist.get("check_interval_minutes", 15)

    logger.info("Modo contínuo: verificando a cada %d minutos", interval)

    # Executar imediatamente na primeira vez
    run_analysis()

    # Agendar análise periódica
    schedule.every(interval).minutes.do(run_analysis)

    # Agendar relatório diário às 18:00 (após fechamento do pregão)
    schedule.every().day.at("18:00").do(run_daily_report)
    logger.info("Relatório diário agendado para 18:00")

    try:
        while True:
            schedule.run_pending()
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("NotifyB3 encerrado pelo usuário.")


if __name__ == "__main__":
    main()
