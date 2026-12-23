"""
PROSPECTA FIM — Backend API
Núcleo de Finanças Insper

Deploy: Railway
Stack: FastAPI + PostgreSQL + APScheduler
Roda o batimento de cotas todo dia às 18h (horário de Brasília)
e expõe uma API REST que o Hub HTML consome.
"""

import os
import json
import logging
from datetime import date, datetime, timedelta
from typing import Optional

import numpy as np
import pandas as pd
import psycopg2
import requests
import yfinance as yf
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from psycopg2.extras import RealDictCursor

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── ANBIMA API ──
ANBIMA_CLIENT_ID     = os.environ.get("ANBIMA_CLIENT_ID", "x8eeOKFhWwvF")
ANBIMA_CLIENT_SECRET = os.environ.get("ANBIMA_CLIENT_SECRET", "0AZiRk0E4rON")
ANBIMA_TOKEN_URL     = "https://api.anbima.com.br/oauth/access-token"
ANBIMA_API_BASE      = "https://api.anbima.com.br/feed/precos-indices/v1"
_anbima_token_cache: dict = {"token": None, "expires_at": 0}

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────
DATABASE_URL = os.environ.get("DATABASE_URL", "")
PL_INICIAL   = 10_000_000.0
DATA_T0      = date(2025, 4, 30)
COTA_T0      = 1.0

# Tickers Yahoo Finance → nome interno
YAHOO_TICKERS = {
    "AVGO":   "AVGO",
    "TTWO":   "TTWO",
    "IVV":    "IVV",
    "IAU":    "IAU",
    "STIP":   "STIP",
    "URNM":   "URNM",
    "REMX":   "REMX",
    "CPER":   "CPER",
    "CORN":   "CORN",
    "CANE":   "CANE",
    "BTC-USD":"Bitcoin",
    "BRL=X":  "USDBRL",
    "EURUSD=X":"EURUSD",
    "EURBRL=X":"EURBRL",   # derivativos de câmbio (DERIVATIVOS_FX)
    "MXNCAD=X":"MXNCAD",
    "CADBRL=X":"CADBRL",
    "^IRX":   "IRX",       # T-bill 3m (% a.a.), carrego do USD/BRL
    "BOVA11.SA":"BOVA11",
    "UTLL11.SA":"UTLL11",
    "RAIL3.SA": "RAIL3",
    "SMAL11.SA":"SMAL11",
    "CURY3.SA": "CURY3",
    "ITUB4.SA": "ITUB4",
    "RENT3.SA": "RENT3",
}

# Carteiras históricas: (data, {ativo: peso})
CARTEIRAS = [
    (date(2025, 4, 30), {
        "LFT 2031":0.14,"NTN-B 2029":0.27,"IAU":0.12,"IVV":0.08
    }),
    (date(2025, 8, 29), {
        "LTN 2032":0.46,"IVV":0.304,"IAU":0.109
    }),
    (date(2025, 9, 30), {
        "LTN 2032":0.45,"BOVA11":0.135,"IAU":0.103,"IVV":0.06
    }),
    (date(2025, 10, 31), {
        "LTN 2032":0.47,"BOVA11":0.115,"IAU":0.075,"IVV":0.06,
        "URNM":0.06,"REMX":0.05,"Bitcoin":0.03,"CPER":0.02
    }),
    (date(2026, 1, 30), {
        "LTN 2032":0.50,"BOVA11":0.115,"IAU":0.075,"IVV":0.06,
        "URNM":0.06,"REMX":0.05,"Bitcoin":0.03,"CPER":0.02
    }),
    (date(2026, 3, 20), {
        "LTN 2032":0.25,"NTN-B 2040":0.13,"LFT 2031":0.15,
        "BOVA11":0.08,"IAU":0.08,"URNM":0.07,"IVV":0.06,
        "REMX":0.05,"STIP":0.03,"Bitcoin":0.03,"RAIL3":0.02,"CPER":0.02
    }),
    (date(2026, 4, 24), {
        "NTN-B 2040":0.185,"LFT 2031":0.15,"LTN 2032":0.13,
        "IVV":0.10,"STIP":0.07,"Swedish Gov Bond":0.05,"IAU":0.05,
        "Siemens Bond":0.04,"BOVA11":0.03,"UTLL11":0.03,
        "CPER":0.025,"URNM":0.02,"REMX":0.02,"RAIL3":0.02,
        "CORN":0.015,"CANE":0.01,"Bitcoin":0.01,
    }),
    (date(2026, 5, 29), {
        "LFT 2031":0.24,"NTN-B 2029":0.195,"NTN-B 2035":0.145,
        "STIP":0.07,"IAU":0.05,"Swedish Gov Bond":0.05,
        "Siemens Bond":0.04,"IVV":0.03,"BOVA11":0.03,"UTLL11":0.03,
        "CPER":0.025,"URNM":0.02,"REMX":0.02,"RAIL3":0.02,
        "CORN":0.015,"CANE":0.01,"Bitcoin":0.01,
    }),
    (date(2026, 8, 6), {
        "LFT 2031":0.240,"NTN-B 2029":0.195,"NTN-B 2035":0.145,
        "STIP":0.070,"IAU":0.050,"IVV":0.040,
        "BOVA11":0.050,"UTLL11":0.040,"RAIL3":0.020,"CURY3":0.030,
        "CPER":0.025,"CORN":0.025,"CANE":0.020,
        "URNM":0.020,"REMX":0.020,"Bitcoin":0.010,
    }),
    (date(2026, 9, 3), {
        "LFT 2031":0.240,"NTN-B 2029":0.195,"NTN-B 2035":0.145,
        "STIP":0.070,"IAU":0.050,"IVV":0.040,
        "BOVA11":0.050,"UTLL11":0.040,"RAIL3":0.020,"CURY3":0.030,
        "CPER":0.025,"CORN":0.025,
        "URNM":0.020,"REMX":0.020,"Bitcoin":0.010,
    }),
    (date(2026, 9, 11), {
        "LFT 2031":0.240,"NTN-B 2029":0.195,"NTN-B 2035":0.145,
        "STIP":0.070,"IAU":0.050,"IVV":0.040,
        "BOVA11":0.050,"UTLL11":0.040,"RAIL3":0.020,"CURY3":0.030,
        "CPER":0.025,"CANE":0.020,
        "URNM":0.020,"REMX":0.020,"Bitcoin":0.010,
    }),
    (date(2026, 9, 16), {
        "LFT 2031":0.240,"NTN-B 2029":0.195,"NTN-B 2035":0.145,
        "STIP":0.070,"IAU":0.050,"IVV":0.040,
        "BOVA11":0.080,"UTLL11":0.020,"RAIL3":0.020,"CURY3":0.030,
        "CPER":0.025,"CANE":0.020,
        "REMX":0.020,"Bitcoin":0.010,
    }),
    (date(2026, 10, 7), {
        "LFT 2031":0.240,"NTN-B 2029":0.195,"NTN-B 2035":0.145,
        "STIP":0.040,"IAU":0.030,"IVV":0.040,
        "BOVA11":0.080,"UTLL11":0.020,"RAIL3":0.020,"CURY3":0.030,
        "ITUB4":0.030,"SMAL11":0.025,"RENT3":0.030,
        "CPER":0.025,"CANE":0.020,
        "REMX":0.020,"Bitcoin":0.010,
    }),
    (date(2026, 10, 9), {
        "LFT 2031":0.240,"NTN-B 2029":0.195,"NTN-B 2035":0.145,
        "STIP":0.030,"IAU":0.030,"IVV":0.040,
        "BOVA11":0.080,"UTLL11":0.020,"RAIL3":0.020,"CURY3":0.030,
        "ITUB4":0.020,"SMAL11":0.045,"RENT3":0.030,
        "CPER":0.025,"CANE":0.020,
        "REMX":0.020,"Bitcoin":0.010,
    }),
    (date(2026, 10, 26), {
        # Zeragem total de ações BR pós-eleição Lula — stop nos preços de abertura
        # Tudo realocado em LFT 2031 + aumento hedge USD/BRL para 20%
        "LFT 2031":0.485,"NTN-B 2029":0.195,"NTN-B 2035":0.145,
        "STIP":0.030,"IAU":0.030,"IVV":0.040,
        "CPER":0.025,"CANE":0.020,
        "REMX":0.020,"Bitcoin":0.010,
    }),
    (date(2026, 11, 3), {
        # Entrada em IVV (7,5%) e AVGO (3%) — saída de LFT 2031 (48,5% → 42%)
        "LFT 2031":0.420,"NTN-B 2029":0.195,"NTN-B 2035":0.145,
        "STIP":0.030,"IAU":0.030,"IVV":0.075,"AVGO":0.030,
        "CPER":0.025,"CANE":0.020,
        "REMX":0.020,"Bitcoin":0.010,
    }),
    (date(2026, 11, 19), {
        # Entrada em TTWO (3%) @ US$ 212,64 — saída de LFT 2031 (42% → 39%)
        "LFT 2031":0.390,"NTN-B 2029":0.195,"NTN-B 2035":0.145,
        "STIP":0.030,"IAU":0.030,"IVV":0.075,"AVGO":0.030,"TTWO":0.030,
        "CPER":0.025,"CANE":0.020,
        "REMX":0.020,"Bitcoin":0.010,
    }),
    (date(2026, 11, 27), {
        # Entrada em Ibovespa via BOVA11 (7%) @ IBOV 166.698,56
        # Encerramento de Bitcoin (1% → 0%) + LFT 2031 (39% → 33%)
        "LFT 2031":0.330,"NTN-B 2029":0.195,"NTN-B 2035":0.145,
        "BOVA11":0.070,
        "STIP":0.030,"IAU":0.030,"IVV":0.075,"AVGO":0.030,"TTWO":0.030,
        "CPER":0.025,"CANE":0.020,
        "REMX":0.020,
    }),
]

# Ativos cotados em USD — FONTE ÚNICA.
# Todo ativo cujo preço no banco está em dólar PRECISA estar aqui; o retorno
# dele vira (preço_hoje × USDBRL_hoje) / (preço_ontem × USDBRL_ontem) − 1.
# Ativo em BRL (B3, Tesouro) NUNCA entra aqui.
ATIVOS_USD = {
    "IVV","IAU","STIP","URNM","REMX","CPER","CORN","CANE",
    "Bitcoin","Swedish Gov Bond","Siemens Bond","AVGO","TTWO",
}

# Futuros/derivativos
FUTUROS = {
    "EUR/BRL":  {"entrada": date(2026, 4, 24), "long": False, "notional": 0.08,  "preco_ref": "EURUSD"},
    "MXN/CAD":  {"entrada": date(2026, 4, 27), "long": True,  "notional": 0.03,  "preco_ref": "MXNCAD"},
    "USD/BRL Long": {
        "entrada": date(2026, 9, 16), "long": True, "notional": 0.20,
        "preco_ref": "USDBRL", "tipo": "FX_hedge",
        "tese": "Hedge eleitoral — proteção contra vitória Lula via long USD/BRL (ampliado 8%→20% em 26/10/2026)",
    },
    "5s10s IRS Steepener": {
        "entrada": date(2026, 9, 16), "long": True, "notional": 0.126,
        "tipo": "IRS_steepener",
        "estrutura": "Receber fixo 5Y USD 9.5M @ 4.79% / Pagar fixo 10Y USD 5.0M @ 4.97%",
        "spread_entrada_bps": 15, "spread_alvo_bps": 35, "spread_stop_bps": 5,
        "spread_revisao_bps": 10,
        "dv01_5y": 4275, "dv01_10y": 4250,
        "margem_usd": 290000,
        "tese": "Desaceleração do Fed derruba mais o 5Y; déficit, oferta de Treasuries e term premium sustentam o 10Y. Spread 10Y-5Y abre de 18bps para 35bps em 6 meses.",
        "prazo": "6 meses",
    },
}

# ─────────────────────────────────────────────
# APP
# ─────────────────────────────────────────────
app = FastAPI(title="Prospecta FIM Backend")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─────────────────────────────────────────────
# DATABASE
# ─────────────────────────────────────────────
def get_conn():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)

def init_db():
    """Cria as tabelas se não existirem."""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS cotas_diarias (
            id          SERIAL PRIMARY KEY,
            data        DATE UNIQUE NOT NULL,
            cota        NUMERIC(12,6) NOT NULL,
            pl          NUMERIC(18,2),
            retorno_dia NUMERIC(12,8),
            created_at  TIMESTAMP DEFAULT NOW()
        );

        CREATE TABLE IF NOT EXISTS precos_ativos (
            id         SERIAL PRIMARY KEY,
            data       DATE NOT NULL,
            ativo      VARCHAR(64) NOT NULL,
            preco      NUMERIC(18,6) NOT NULL,
            fonte      VARCHAR(32),
            created_at TIMESTAMP DEFAULT NOW(),
            UNIQUE(data, ativo)
        );

        CREATE TABLE IF NOT EXISTS cdi_mensal (
            mes        VARCHAR(7) PRIMARY KEY,  -- formato YYYY-MM
            taxa       NUMERIC(8,6) NOT NULL,
            created_at TIMESTAMP DEFAULT NOW()
        );

        CREATE TABLE IF NOT EXISTS precos_manuais (
            ativo      VARCHAR(64) PRIMARY KEY,
            preco      NUMERIC(18,6) NOT NULL,
            data_ref   DATE NOT NULL,
            updated_at TIMESTAMP DEFAULT NOW()
        );

        CREATE TABLE IF NOT EXISTS pesos_meta (
            id         SERIAL PRIMARY KEY,
            data_ini   DATE NOT NULL,
            ativo      VARCHAR(64) NOT NULL,
            peso       NUMERIC(8,6) NOT NULL,
            created_at TIMESTAMP DEFAULT NOW(),
            UNIQUE(data_ini, ativo)
        );
    """)
    conn.commit()
    cur.close()
    conn.close()
    logger.info("Database initialized")

    # Inserir CDI histórico se tabela estiver vazia
    _seed_cdi()

def _seed_cdi():
    """Insere o CDI histórico conhecido."""
    cdi_historico = {
        "2025-05": 0.01140, "2025-06": 0.01100, "2025-07": 0.01280,
        "2025-08": 0.01160, "2025-09": 0.01220, "2025-10": 0.01280,
        "2025-11": 0.01050, "2025-12": 0.01220, "2026-01": 0.01160,
        "2026-02": 0.01000, "2026-03": 0.01210, "2026-04": 0.01090,
        "2026-05": 0.01070,
    }
    conn = get_conn()
    cur = conn.cursor()
    for mes, taxa in cdi_historico.items():
        cur.execute("""
            INSERT INTO cdi_mensal (mes, taxa)
            VALUES (%s, %s)
            ON CONFLICT (mes) DO NOTHING
        """, (mes, taxa))
    conn.commit()
    cur.close()
    conn.close()

# ─────────────────────────────────────────────
# CDI automático (Banco Central, SGS)
#   série 4391 = CDI acumulado no mês (% a.m.), para meses fechados
#   série 12   = CDI diário (% a.d.), para o mês corrente (parcial, acumulado até hoje)
# ─────────────────────────────────────────────
BCB_SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{serie}/dados"


def _bcb_serie(serie: int, ini: date, fim: date) -> list:
    r = requests.get(
        BCB_SGS.format(serie=serie),
        params={"formato": "json", "dataInicial": ini.strftime("%d/%m/%Y"), "dataFinal": fim.strftime("%d/%m/%Y")},
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=20,
    )
    r.raise_for_status()
    return r.json()


def fetch_bcb_cdi(mes: str) -> Optional[float]:
    """CDI do mês 'YYYY-MM' em decimal (0.0105 = 1,05%). Mês corrente: acumulado até hoje."""
    try:
        ano, m = int(mes[:4]), int(mes[5:7])
        ini = date(ano, m, 1)
        fim = (date(ano + (m == 12), m % 12 + 1, 1) - timedelta(days=1))
        hoje = date.today()
        if ini > hoje:
            return None
        if fim < hoje.replace(day=1):  # mês fechado
            dados = _bcb_serie(4391, ini, fim)
            if dados:
                return round(float(dados[-1]["valor"]) / 100, 6)
        dados = _bcb_serie(12, ini, min(fim, hoje))  # mês corrente (ou 4391 ainda sem o mês)
        if not dados:
            return None
        acum = 1.0
        for d in dados:
            acum *= 1 + float(d["valor"]) / 100
        return round(acum - 1, 6)
    except Exception as e:
        logger.warning(f"BCB CDI {mes}: {e}")
        return None


def atualizar_cdi(meses_atras: int = 12) -> dict:
    """
    Completa o cdi_mensal com o CDI do BCB: meses que faltam, o mês anterior (troca o parcial
    pelo fechado) e o mês corrente (parcial). Meses antigos já cadastrados não são alterados.
    """
    hoje = date.today()
    gravados = {}
    a, m = hoje.year, hoje.month
    meses = []
    for _ in range(meses_atras + 1):
        meses.append(f"{a:04d}-{m:02d}")
        a, m = (a - 1, 12) if m == 1 else (a, m - 1)
    inicio_fundo = "2025-05"
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT mes FROM cdi_mensal")
    existentes = {str(r["mes"])[:7] for r in cur.fetchall()}
    recentes = set(sorted(meses)[-2:])  # mês anterior e mês corrente
    for mes in sorted(meses):
        if mes < inicio_fundo or (mes in existentes and mes not in recentes):
            continue
        taxa = fetch_bcb_cdi(mes)
        if taxa is None:
            continue
        cur.execute("""
            INSERT INTO cdi_mensal (mes, taxa) VALUES (%s, %s)
            ON CONFLICT (mes) DO UPDATE SET taxa = EXCLUDED.taxa
        """, (mes, taxa))
        gravados[mes] = taxa
    conn.commit()
    cur.close()
    conn.close()
    logger.info(f"CDI atualizado do BCB: {gravados}")
    return gravados


@app.post("/api/cdi/atualizar")
def api_atualizar_cdi(meses_atras: int = 12):
    """Busca o CDI no BCB e grava os últimos meses (o mês corrente fica parcial até fechar)."""
    try:
        return {"ok": True, "gravados": atualizar_cdi(meses_atras)}
    except Exception as e:
        raise HTTPException(500, str(e))

# ─────────────────────────────────────────────
# BUSCA DE PREÇOS
# ─────────────────────────────────────────────
def fetch_yahoo_single(ticker: str) -> Optional[float]:
    """Busca preço de um ticker via Yahoo Finance API v8 (sem yfinance)."""
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval=1d&range=5d"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json",
        }
        r = requests.get(url, headers=headers, timeout=15)
        if r.status_code != 200:
            logger.warning(f"Yahoo v8 {ticker}: HTTP {r.status_code}")
            return None
        data_json = r.json()
        result = data_json.get("chart", {}).get("result", [])
        if not result:
            return None
        closes = result[0].get("indicators", {}).get("quote", [{}])[0].get("close", [])
        closes = [c for c in closes if c is not None]
        return float(closes[-1]) if closes else None
    except Exception as e:
        logger.warning(f"Yahoo v8 {ticker}: {e}")
        return None

def fetch_yahoo_v2(ticker: str) -> Optional[float]:
    """Busca preço via Yahoo Finance v7."""
    try:
        url = f"https://query2.finance.yahoo.com/v8/finance/chart/{ticker}?interval=1d&range=5d"
        headers = {"User-Agent": "Mozilla/5.0"}
        r = requests.get(url, headers=headers, timeout=15)
        if r.status_code != 200:
            return None
        data_json = r.json()
        result = data_json.get("chart", {}).get("result", [])
        if not result:
            return None
        closes = result[0].get("indicators", {}).get("quote", [{}])[0].get("close", [])
        closes = [c for c in closes if c is not None]
        return float(closes[-1]) if closes else None
    except Exception as e:
        logger.warning(f"Yahoo v2 {ticker}: {e}")
        return None

def fetch_yahoo(tickers: list, data: date) -> dict:
    """Busca preços de fechamento do Yahoo Finance — tenta múltiplos métodos."""
    precos = {}

    # Método 1: yfinance library
    try:
        start = data - timedelta(days=5)
        end   = data + timedelta(days=1)
        raw = yf.download(
            tickers, start=start.isoformat(), end=end.isoformat(),
            auto_adjust=True, progress=False, threads=False
        )
        if not raw.empty:
            close = raw["Close"] if len(tickers) > 1 else raw[["Close"]]
            if len(tickers) > 1:
                close.columns = tickers
            for t in tickers:
                if t in close.columns:
                    series = close[t].dropna()
                    if not series.empty:
                        precos[t] = float(series.iloc[-1])
            if precos:
                logger.info(f"  yfinance: {len(precos)}/{len(tickers)} preços")
                return precos
    except Exception as e:
        logger.warning(f"yfinance failed: {e}")

    # Método 2: Yahoo Finance API v8 diretamente
    logger.info("  Tentando Yahoo Finance API v8...")
    for t in tickers:
        if t not in precos:
            p = fetch_yahoo_single(t)
            if p is None:
                p = fetch_yahoo_v2(t)
            if p is not None:
                precos[t] = p
            else:
                logger.warning(f"  Sem preço para {t}")

    logger.info(f"  Yahoo API: {len(precos)}/{len(tickers)} preços obtidos")
    return precos

def get_anbima_token() -> Optional[str]:
    """Obtém token OAuth2 da ANBIMA com cache (Basic Auth)."""
    import time, base64
    now = time.time()
    if _anbima_token_cache["token"] and now < _anbima_token_cache["expires_at"] - 60:
        return _anbima_token_cache["token"]
    try:
        credentials = base64.b64encode(
            f"{ANBIMA_CLIENT_ID}:{ANBIMA_CLIENT_SECRET}".encode()
        ).decode()
        r = requests.post(
            ANBIMA_TOKEN_URL,
            data={"grant_type": "client_credentials"},
            headers={
                "Authorization": f"Basic {credentials}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            timeout=15,
        )
        if r.status_code not in (200, 201):
            logger.error(f"ANBIMA token error: {r.status_code} {r.text[:200]}")
            return None
        data = r.json()
        _anbima_token_cache["token"] = data["access_token"]
        _anbima_token_cache["expires_at"] = now + int(data.get("expires_in", 3600))
        logger.info("ANBIMA token obtido com sucesso")
        return _anbima_token_cache["token"]
    except Exception as e:
        logger.error(f"ANBIMA token exception: {e}")
        return None


_tesouro_fontes: dict = {}   # ativo -> 'tesouro_oficial' (PU do Tesouro) ou 'tesouro' (provisório pela Selic)


def fetch_anbima_pu(data_ref: date) -> dict:
    """
    PUs dos Tesouros (apesar do nome, não usa a ANBIMA).
    1. Se o PU oficial do dia já saiu no Tesouro Transparente, usa ele (marcação a mercado).
    2. Senão (o normal às 18h, porque a planilha sai com um dia de atraso), PU provisório:
       PU_ontem * (1 + Selic over do dia). A conciliação da manhã seguinte troca pelo oficial.
    """
    precos = {}
    _tesouro_fontes.clear()
    oficiais = td_precos_oficiais()

    try:
        # ── Busca taxa Selic over do dia via BCB ──
        # Serie 11 = Selic over diária (% ao dia)
        data_br = data_ref.strftime("%d/%m/%Y")
        url_selic = (
            f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.11/dados"
            f"?formato=json&dataInicial={data_br}&dataFinal={data_br}"
        )
        r_selic = requests.get(url_selic, timeout=10)

        taxa_selic = None
        if r_selic.status_code == 200:
            selic_data = r_selic.json()
            if selic_data and len(selic_data) > 0:
                taxa_selic = float(selic_data[0]['valor'])
                logger.info(f"BCB Selic {data_ref}: {taxa_selic}% ao dia")

        # Se nao encontrou a taxa do dia (fim de semana, feriado),
        # busca a ultima taxa disponivel
        if taxa_selic is None:
            r_selic2 = requests.get(
                "https://api.bcb.gov.br/dados/serie/bcdata.sgs.11/dados/ultimos/1?formato=json",
                timeout=10
            )
            if r_selic2.status_code == 200:
                dados = r_selic2.json()
                if dados:
                    taxa_selic = float(dados[0]['valor'])
                    logger.info(f"BCB Selic fallback (ultimo): {taxa_selic}%")

        if taxa_selic is None:
            # Estimativa conservadora: Selic 14% a.a. / 252 dias
            taxa_selic = 14.0 / 252 / 100 * 100  # ~0.0556% ao dia
            logger.warning(f"BCB indisponivel — usando taxa estimada {taxa_selic}%")

        # ── Busca PU anterior do banco ──
        conn = get_conn()
        cur = conn.cursor()

        for titulo, nome in [('LFT 2031', 'LFT 2031'),
                              ('NTN-B 2029', 'NTN-B 2029'),
                              ('NTN-B 2035', 'NTN-B 2035')]:
            pu_oficial = (oficiais.get(nome) or {}).get(data_ref)
            if pu_oficial:
                precos[nome] = pu_oficial
                _tesouro_fontes[nome] = "tesouro_oficial"
                logger.info(f"{nome}: PU oficial {pu_oficial} ({data_ref})")
                continue
            cur.execute("""
                SELECT preco, data FROM precos_ativos
                WHERE ativo = %s AND data < %s
                AND preco > 1000
                ORDER BY data DESC LIMIT 1
            """, (nome, data_ref))
            row = cur.fetchone()

            if row:
                pu_ant = float(row['preco'])
                data_ant = row['data']
                # Calcula quantos dias uteis passaram para compor corretamente
                # (simplificado: aplica 1 vez a taxa — ok para dias consecutivos)
                pu_novo = round(pu_ant * (1 + taxa_selic / 100), 6)
                precos[nome] = pu_novo
                _tesouro_fontes[nome] = "tesouro"
                logger.info(f"{nome}: {pu_ant} ({data_ant}) → {pu_novo} (+{taxa_selic}%)")
            else:
                logger.warning(f"{nome}: sem PU anterior no banco para {data_ref}")

        cur.close()
        conn.close()

    except Exception as e:
        logger.error(f"fetch_anbima_pu error: {e}")

    return precos


def fetch_tesouro(data: date) -> dict:
    """
    Calcula PUs dos Tesouros via BCB (Selic over diária).
    Não usa mais a API do Tesouro Direto — ela retorna valores desatualizados.
    """
    return fetch_anbima_pu(data)



def get_carteira_vigente(data: date) -> dict:
    """Retorna a carteira vigente para uma data (ultimo rebalance anterior)."""
    carteira_vigente = {}
    for data_inicio, carteira in CARTEIRAS:
        if data >= data_inicio:
            carteira_vigente = carteira
        else:
            break
    return carteira_vigente


def run_batimento(data: date = None):
    """
    Executa o batimento de cotas para uma data.
    Busca precos, calcula retorno ponderado, salva nova cota.
    Ignora fins de semana automaticamente.
    """
    if data is None:
        data = date.today()

    # Pula fins de semana e feriados nacionais (sem cota em dia sem pregão)
    if data.weekday() >= 5:
        logger.info(f"Batimento ignorado — fim de semana: {data}")
        return
    if data in feriados_br(data.year):
        logger.info(f"Batimento ignorado — feriado ({feriados_br(data.year)[data]}): {data}")
        return

    logger.info(f"=== Batimento: {data} ===")

    today = date.today()
    is_historical = data < today

    # Busca precos
    carteira = get_carteira_vigente(data)
    ativos_yahoo = [t for t in YAHOO_TICKERS.keys()]
    yahoo_precos_raw = fetch_yahoo(ativos_yahoo, data)
    yahoo_precos = {YAHOO_TICKERS[k]: v for k, v in yahoo_precos_raw.items() if k in YAHOO_TICKERS}

    tesouro_precos = fetch_tesouro(data)

    manuais = get_precos_manuais()
    precos_hoje = {**yahoo_precos, **tesouro_precos, **manuais}

    conn = get_conn()
    cur = conn.cursor()

    TESOUROS = {"LFT 2031", "NTN-B 2029", "NTN-B 2035", "LTN 2032"}

    for ativo, preco in precos_hoje.items():
        # Rejeita PUs de Tesouros claramente errados (< 1000)
        if ativo in TESOUROS and float(preco) < 1000:
            logger.warning(f"PU invalido rejeitado: {ativo} = {preco}")
            continue
        # Rejeita PU congelado (igual ao anterior para Tesouros)
        if ativo in TESOUROS:
            cur.execute("""
                SELECT preco FROM precos_ativos
                WHERE ativo = %s ORDER BY data DESC LIMIT 1
            """, (ativo,))
            last = cur.fetchone()
            if last and abs(float(last["preco"]) - float(preco)) < 0.01:
                logger.warning(f"PU congelado rejeitado: {ativo} = {preco}")
                continue
        fonte = "yahoo" if ativo in yahoo_precos else (
            _tesouro_fontes.get(ativo, "tesouro") if ativo in tesouro_precos else "manual")
        cur.execute("""
            INSERT INTO precos_ativos (data, ativo, preco, fonte)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (data, ativo) DO UPDATE
                SET preco = EXCLUDED.preco, fonte = EXCLUDED.fonte
                WHERE precos_ativos.fonte <> 'manual'
        """, (data, ativo, preco, fonte))

    conn.commit()

    # Calcula retorno do dia
    cur.execute("""
        SELECT data, cota FROM cotas_diarias
        WHERE data < %s ORDER BY data DESC LIMIT 1
    """, (data,))
    row_ant = cur.fetchone()
    cota_anterior = float(row_ant["cota"]) if row_ant else 1.0
    data_anterior = row_ant["data"] if row_ant else None

    ativos_usd = ATIVOS_USD

    cur.execute("""
        SELECT preco FROM precos_ativos
        WHERE ativo = 'USDBRL' AND data <= %s ORDER BY data DESC LIMIT 1
    """, (data,))
    fx_h = cur.fetchone()
    usdbrl_h = float(fx_h["preco"]) if fx_h else None

    cur.execute("""
        SELECT preco FROM precos_ativos
        WHERE ativo = 'USDBRL' AND data < %s ORDER BY data DESC LIMIT 1
    """, (data,))
    fx_a = cur.fetchone()
    usdbrl_a = float(fx_a["preco"]) if fx_a else None

    retorno_total = 0.0
    for ativo, peso in carteira.items():
        cur.execute("""
            SELECT preco, data FROM precos_ativos
            WHERE ativo = %s AND data <= %s ORDER BY data DESC LIMIT 1
        """, (ativo, data))
        ph = cur.fetchone()
        cur.execute("""
            SELECT preco, data FROM precos_ativos
            WHERE ativo = %s AND data < %s ORDER BY data DESC LIMIT 1
        """, (ativo, data))
        pa = cur.fetchone()
        if not ph or not pa:
            continue
        ph_v = float(ph["preco"])
        pa_v = float(pa["preco"])
        if pa_v <= 0:
            continue
        if ativo in ativos_usd and usdbrl_h and usdbrl_a and usdbrl_a > 0:
            ret = (ph_v * usdbrl_h) / (pa_v * usdbrl_a) - 1
        else:
            # NTN-B com cupom: o PU cai no dia do cupom, mas o cupom é dinheiro do fundo
            ret = (ph_v + cupom_ntnb(ativo, pa["data"], ph["data"])) / pa_v - 1
        retorno_total += peso * ret

    # Derivativos de câmbio (marcados a mercado todo dia, fora dos pesos)
    ret_fx, det_fx = retorno_cambio(cur, data, data_anterior, cota_anterior)
    if det_fx:
        logger.info(f"Câmbio {data}: {ret_fx*100:+.4f}% do PL " +
                    ", ".join(f"{k} R$ {v:,.0f}" for k, v in det_fx.items()))
    retorno_total += ret_fx

    nova_cota = round(cota_anterior * (1 + retorno_total), 10)
    pl_novo = round(nova_cota * 10_000_000, 2)

    cur.execute("""
        INSERT INTO cotas_diarias (data, cota, retorno_dia, pl)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (data) DO UPDATE
        SET cota=EXCLUDED.cota, retorno_dia=EXCLUDED.retorno_dia, pl=EXCLUDED.pl
    """, (data, nova_cota, retorno_total, pl_novo))
    conn.commit()
    cur.close()
    conn.close()

    logger.info(f"Batimento {data}: cota={nova_cota} retorno={retorno_total:.6f}")
    return {"data": str(data), "cota": nova_cota, "retorno": retorno_total, "pl": pl_novo}


def get_precos_manuais() -> dict:
    """Busca precos inseridos manualmente (Swedish Bond, Siemens Bond)."""
    precos = {}
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT DISTINCT ON (ativo) ativo, preco
            FROM precos_ativos
            WHERE fonte = 'manual' AND ativo IN ('Swedish Gov Bond', 'Siemens Bond')
            ORDER BY ativo, data DESC
        """)
        for row in cur.fetchall():
            precos[row["ativo"]] = float(row["preco"])
        cur.close()
        conn.close()
    except Exception as e:
        logger.warning(f"get_precos_manuais: {e}")
    return precos


@app.put("/api/cdi")
def upsert_cdi(mes: str, taxa: float):
    """
    Atualiza o CDI de um mês. mes = 'YYYY-MM', taxa = decimal (ex: 0.0107)
    Chamado automaticamente pelo scheduler ou manualmente pelo Hub.
    """
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO cdi_mensal (mes, taxa)
        VALUES (%s, %s)
        ON CONFLICT (mes) DO UPDATE SET taxa = EXCLUDED.taxa
    """, (mes, taxa))
    conn.commit()
    cur.close()
    conn.close()

    # Tenta buscar do BCB automaticamente
    taxa_bcb = fetch_bcb_cdi(mes)
    if taxa_bcb:
        cur2 = conn.cursor() if not conn.closed else get_conn().cursor()
        conn2 = get_conn()
        cur2 = conn2.cursor()
        cur2.execute("""
            INSERT INTO cdi_mensal (mes, taxa)
            VALUES (%s, %s)
            ON CONFLICT (mes) DO UPDATE SET taxa = EXCLUDED.taxa
        """, (mes, taxa_bcb))
        conn2.commit()
        cur2.close()
        conn2.close()
        return {"ok": True, "mes": mes, "taxa": taxa_bcb, "fonte": "BCB"}

    return {"ok": True, "mes": mes, "taxa": taxa, "fonte": "manual"}

@app.get("/api/cdi")
def get_cdi():
    """Retorna todos os CDIs registrados."""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT mes, taxa FROM cdi_mensal ORDER BY mes")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]

@app.get("/api/carteira")
def get_carteira_atual():
    """Retorna a carteira vigente com pesos."""
    hoje = date.today()
    carteira = get_carteira_vigente(hoje)
    return {
        "data": str(hoje),
        "posicoes": [{"ativo": k, "peso": v} for k, v in carteira.items()],
        "derivativos": [
            {
                "nome": k,
                "long": v["long"],
                "notional": v["notional"],
                "entrada": str(v["entrada"])
            }
            for k, v in FUTUROS.items()
            if v["entrada"] <= hoje
        ]
    }


@app.post("/api/carga-historica")
def carga_historica(payload: dict):
    """
    Endpoint de carga histórica — usado uma única vez para popular o banco
    com o histórico de cotas desde o início do fundo.
    Payload: {data, cota, pl, retorno}
    """
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO cotas_diarias (data, cota, pl, retorno_dia)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (data) DO UPDATE
            SET cota = EXCLUDED.cota,
                pl = EXCLUDED.pl,
                retorno_dia = EXCLUDED.retorno_dia
        """, (
            payload["data"],
            payload["cota"],
            payload.get("pl"),
            payload.get("retorno")
        ))
        conn.commit()
        cur.close()
        conn.close()
        return {"ok": True, "data": payload["data"]}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.delete("/api/cota/{data_str}")
def delete_cota(data_str: str):
    """Remove uma cota específica do banco (usado para limpar dias zerados)."""
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("DELETE FROM cotas_diarias WHERE data = %s", (data_str,))
        deleted = cur.rowcount
        conn.commit()
        cur.close()
        conn.close()
        return {"ok": True, "data": data_str, "deleted": deleted}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/api/carga-precos")
def carga_precos(payload: dict):
    """
    Carrega preços históricos diretamente na tabela precos_ativos.
    Usado para popular dados históricos de Tesouros e outros ativos.
    Payload: {data, ativo, preco, fonte}
    """
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO precos_ativos (data, ativo, preco, fonte)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (data, ativo) DO UPDATE
            SET preco = EXCLUDED.preco, fonte = EXCLUDED.fonte
        """, (
            payload["data"],
            payload["ativo"],
            payload["preco"],
            payload.get("fonte", "manual")
        ))
        conn.commit()
        cur.close()
        conn.close()
        return {"ok": True, "data": payload["data"], "ativo": payload["ativo"]}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.delete("/api/preco/{ativo}/{data_str}")
def delete_preco(ativo: str, data_str: str):
    """Remove um preço específico de um ativo em uma data."""
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM precos_ativos WHERE ativo = %s AND data = %s",
            (ativo, data_str)
        )
        deleted = cur.rowcount
        conn.commit()
        cur.close()
        conn.close()
        return {"ok": True, "ativo": ativo, "data": data_str, "deleted": deleted}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.get("/api/atribuicao")
def get_atribuicao(mes: str):
    """
    Retorna atribuicao de performance por ativo num mes.
    mes = 'YYYY-MM'

    Calculo por subperiodos: divide o mes nos intervalos definidos pelos
    rebalanceamentos ocorridos dentro do mes. Para cada subperiodo usa a
    carteira vigente naquele intervalo, calcula a contribuicao de cada
    ativo e acumula. Assim o numero bate com o retorno real da cota.
    """
    try:
        conn = get_conn()
        cur = conn.cursor()

        ano, m = int(mes[:4]), int(mes[5:7])
        mes_inicio_dt = date(ano, m, 1)
        mes_inicio    = str(mes_inicio_dt)
        if m == 12:
            mes_fim_dt = date(ano+1, 1, 1)
        else:
            mes_fim_dt = date(ano, m+1, 1)
        mes_fim_str = str(mes_fim_dt)

        # Cotas do mes
        cur.execute("""
            SELECT data, cota, retorno_dia FROM cotas_diarias
            WHERE data >= %s AND data < %s
            ORDER BY data
        """, (mes_inicio, mes_fim_str))
        cotas_mes = cur.fetchall()

        if not cotas_mes:
            raise HTTPException(404, "Sem cotas para este mes")

        data_inicio_str = str(cotas_mes[0]['data'])
        data_fim_str    = str(cotas_mes[-1]['data'])
        data_fim_dt     = date.fromisoformat(data_fim_str)

        # Retorno total do mes via cotas (fonte da verdade)
        cur.execute("""
            SELECT cota FROM cotas_diarias
            WHERE data < %s ORDER BY data DESC LIMIT 1
        """, (mes_inicio,))
        row_ant = cur.fetchone()
        cota_inicio = float(row_ant['cota']) if row_ant else 1.0
        cota_fim    = float(cotas_mes[-1]['cota'])
        ret_total   = cota_fim / cota_inicio - 1 if cota_inicio > 0 else 0

        ativos_usd = ATIVOS_USD
        TESOUROS_SET = {"LFT 2031", "NTN-B 2029", "NTN-B 2035", "LTN 2032"}

        # ── Monta subperiodos do mes ──────────────────────────────────────────
        # Cada rebalanceamento dentro do mes cria uma fronteira de subperiodo.
        # subperiodos = lista de (data_inicio_sub, data_fim_sub, carteira)
        # onde data_inicio_sub é exclusive (preco ref) e data_fim_sub é inclusive.

        # Datas de rebalanceamento dentro do mes (inclusive)
        datas_rebal_no_mes = sorted([
            d for d, _ in CARTEIRAS
            if mes_inicio_dt <= d <= data_fim_dt
        ])

        # Fronteiras: inicio do mes + cada rebalanceamento no mes
        fronteiras = [mes_inicio_dt] + datas_rebal_no_mes

        subperiodos = []
        for i, f_ini in enumerate(fronteiras):
            f_fim = data_fim_dt  # ultimo subperiodo vai ate o fim do mes
            if i + 1 < len(fronteiras):
                # Subperiodo vai ate o dia ANTES do proximo rebalanceamento
                proximo = fronteiras[i + 1]
                # Ultimo dia util antes do proximo rebalance
                f_fim_candidato = proximo - timedelta(days=1)
                # Avanca para tras ate encontrar dia com cota (pula fins de semana/feriados)
                cur.execute("""
                    SELECT data FROM cotas_diarias
                    WHERE data >= %s AND data < %s
                    ORDER BY data DESC LIMIT 1
                """, (str(f_ini), str(proximo)))
                row_ult = cur.fetchone()
                if not row_ult:
                    continue  # Sem cotas nesse subperiodo, pula
                f_fim_sub = row_ult['data']
            else:
                f_fim_sub = data_fim_dt

            # Carteira vigente neste subperiodo
            cart_sub = get_carteira_vigente(f_ini if i == 0 else fronteiras[i])

            subperiodos.append({
                "ini": f_ini,          # exclusive — preco de referencia
                "fim": f_fim_sub,       # inclusive
                "carteira": cart_sub,
            })

        # ── Acumula contribuicoes por ativo em todos os subperiodos ──────────
        contrib_por_ativo: dict[str, float] = {}
        peso_final_por_ativo: dict[str, float] = {}

        # Carteira final (para exibir peso atual)
        carteira_final = get_carteira_vigente(data_fim_dt)
        for a in carteira_final:
            peso_final_por_ativo[a] = carteira_final[a]

        for sp in subperiodos:
            ini_str = str(sp["ini"])
            fim_str = str(sp["fim"])
            cart    = sp["carteira"]

            for ativo, peso in cart.items():
                # Preco de referencia: ultimo disponivel ANTES do inicio do subperiodo
                cur.execute("""
                    SELECT preco FROM precos_ativos
                    WHERE ativo = %s AND data < %s
                    ORDER BY data DESC LIMIT 1
                """, (ativo, ini_str))
                row_i = cur.fetchone()

                # Ativo sem historico antes: usa primeiro preco dentro do subperiodo
                if not row_i:
                    cur.execute("""
                        SELECT preco FROM precos_ativos
                        WHERE ativo = %s AND data >= %s AND data <= %s
                        ORDER BY data ASC LIMIT 1
                    """, (ativo, ini_str, fim_str))
                    row_i = cur.fetchone()

                # Preco no fim do subperiodo
                cur.execute("""
                    SELECT preco FROM precos_ativos
                    WHERE ativo = %s AND data <= %s
                    ORDER BY data DESC LIMIT 1
                """, (ativo, fim_str))
                row_f = cur.fetchone()

                if not row_i or not row_f:
                    continue

                pi = float(row_i['preco'])
                pf = float(row_f['preco'])
                if pi <= 0:
                    continue

                # Valida PUs de Tesouros congelados — recalcula via Selic
                if ativo in TESOUROS_SET and pf <= pi * 1.0001:
                    try:
                        d_ini_br = sp["ini"].strftime("%d/%m/%Y")
                        d_fim_br = sp["fim"].strftime("%d/%m/%Y") if hasattr(sp["fim"], "strftime") else date.fromisoformat(fim_str).strftime("%d/%m/%Y")
                        r_s = requests.get(
                            f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.11/dados"
                            f"?formato=json&dataInicial={d_ini_br}&dataFinal={d_fim_br}",
                            timeout=8
                        )
                        if r_s.status_code == 200 and r_s.json():
                            fator = 1.0
                            for item in r_s.json():
                                fator *= (1 + float(item["valor"]) / 100)
                            cur.execute("""
                                SELECT preco FROM precos_ativos
                                WHERE ativo = %s AND data < %s AND preco > 1000
                                ORDER BY data DESC LIMIT 1
                            """, (ativo, ini_str))
                            row_pi_corr = cur.fetchone()
                            if row_pi_corr:
                                pi = float(row_pi_corr["preco"])
                                pf = round(pi * fator, 6)
                    except Exception as e_selic:
                        logger.warning(f"Atrib Selic recalc {ativo} [{ini_str}→{fim_str}]: {e_selic}")

                # Calcula variacao do subperiodo
                if ativo in ativos_usd:
                    cur.execute("""
                        SELECT preco FROM precos_ativos
                        WHERE ativo = 'USDBRL' AND data < %s
                        ORDER BY data DESC LIMIT 1
                    """, (ini_str,))
                    fx_i = cur.fetchone()
                    cur.execute("""
                        SELECT preco FROM precos_ativos
                        WHERE ativo = 'USDBRL' AND data <= %s
                        ORDER BY data DESC LIMIT 1
                    """, (fim_str,))
                    fx_f = cur.fetchone()
                    if fx_i and fx_f and float(fx_i['preco']) > 0:
                        val_i = pi * float(fx_i['preco'])
                        val_f = pf * float(fx_f['preco'])
                        var_sub = val_f / val_i - 1
                    else:
                        var_sub = pf / pi - 1
                else:
                    var_sub = pf / pi - 1

                contrib_sub = peso * var_sub
                contrib_por_ativo[ativo] = contrib_por_ativo.get(ativo, 0.0) + contrib_sub

        # ── Monta resultado final ─────────────────────────────────────────────
        # Todos os ativos que apareceram em algum subperiodo
        todos_ativos = set(contrib_por_ativo.keys())

        # Para exibir var_mes aproximada: contrib / peso_final (ou peso do ultimo subperiodo)
        resultado = []
        for ativo in todos_ativos:
            peso_exib = peso_final_por_ativo.get(ativo)
            if peso_exib is None:
                # Ativo saiu da carteira no rebalance — busca ultimo peso
                for _, cart in reversed(CARTEIRAS):
                    if ativo in cart:
                        peso_exib = cart[ativo]
                        break
            if peso_exib is None:
                peso_exib = 0.0

            contrib = contrib_por_ativo[ativo]
            var_mes_aprox = contrib / peso_exib if peso_exib > 0 else 0.0

            resultado.append({
                "ativo": ativo,
                "peso": round(peso_exib, 4),
                "var_mes": round(var_mes_aprox, 6),
                "contribuicao": round(contrib, 6),
                "sem_dados": False,
            })

        # Ordena: piores primeiro
        resultado.sort(key=lambda x: (x.get('contribuicao') or 0))

        cur.close()
        conn.close()

        return {
            "mes": mes,
            "data_inicio": data_inicio_str,
            "data_fim": data_fim_str,
            "retorno_mes": round(ret_total, 6),
            "ativos": resultado
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))

def get_pesos_meta(data: date) -> dict:
    """Pesos-alvo da carteira vigente na data."""
    return dict(get_carteira_vigente(data))


def _data_ultimo_rebalance(data: date):
    d0 = None
    for data_inicio, _ in CARTEIRAS:
        if data >= data_inicio:
            d0 = data_inicio
        else:
            break
    return d0


def calcular_pesos_reais(data: date) -> dict:
    """
    Peso real de cada ativo hoje, partindo dos pesos-alvo no último rebalance
    e deixando cada posição andar com o próprio preço (em BRL) desde então.
    Ativo sem preço no período fica com o peso-alvo.
    """
    carteira = get_carteira_vigente(data)
    d0 = _data_ultimo_rebalance(data)
    if not carteira or d0 is None:
        return {}
    conn = get_conn()
    cur = conn.cursor()

    def preco_ate(ativo, dt):
        cur.execute("""
            SELECT preco FROM precos_ativos
            WHERE ativo = %s AND data <= %s ORDER BY data DESC LIMIT 1
        """, (ativo, dt))
        r = cur.fetchone()
        return float(r["preco"]) if r else None

    fx0, fx1 = preco_ate("USDBRL", d0), preco_ate("USDBRL", data)
    valores = {}
    for ativo, peso in carteira.items():
        p0, p1 = preco_ate(ativo, d0), preco_ate(ativo, data)
        fator = 1.0
        if p0 and p1 and p0 > 0:
            fator = p1 / p0
            if ativo in ATIVOS_USD and fx0 and fx1:
                fator *= fx1 / fx0
        valores[ativo] = peso * fator
    cur.close()
    conn.close()
    total = sum(valores.values())
    if total <= 0:
        return dict(carteira)
    return {a: v / total for a, v in valores.items()}


@app.get("/api/pesos-reais")
def get_pesos_reais():
    """
    Retorna pesos meta e pesos reais de cada ativo com desvio calculado.
    Alerta quando desvio >= 3 pontos percentuais.
    """
    try:
        hoje = date.today()
        pesos_meta   = get_pesos_meta(hoje)
        pesos_reais  = calcular_pesos_reais(hoje)

        resultado = []
        for ativo, peso_meta in pesos_meta.items():
            peso_real = pesos_reais.get(ativo, peso_meta)
            desvio    = peso_real - peso_meta
            alerta    = abs(desvio) >= 0.03  # 3 pontos percentuais

            resultado.append({
                "ativo":      ativo,
                "peso_meta":  round(peso_meta, 4),
                "peso_real":  round(peso_real, 4),
                "desvio":     round(desvio, 4),
                "alerta":     alerta,
            })

        # Ordena por desvio absoluto (maiores desvios primeiro)
        resultado.sort(key=lambda x: abs(x["desvio"]), reverse=True)

        alertas = [r for r in resultado if r["alerta"]]

        return {
            "data":    str(hoje),
            "ativos":  resultado,
            "n_alertas": len(alertas),
            "alertas": alertas,
        }
    except Exception as e:
        raise HTTPException(500, str(e))




@app.post("/api/preco-manual")
def inserir_preco_manual(payload: dict):
    """Insere ou atualiza preco de um ativo no banco."""
    try:
        data_str = payload.get("data")
        ativo    = payload.get("ativo")
        preco    = payload.get("preco")
        fonte    = payload.get("fonte", "manual")
        if not data_str or not ativo or preco is None:
            raise HTTPException(400, "data, ativo e preco sao obrigatorios")
        conn = get_conn()
        cur  = conn.cursor()
        cur.execute("""
            INSERT INTO precos_ativos (data, ativo, preco, fonte)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (data, ativo) DO UPDATE SET preco = EXCLUDED.preco, fonte = EXCLUDED.fonte
        """, (data_str, ativo, float(preco), fonte))
        conn.commit()
        cur.close()
        conn.close()
        return {"ok": True, "data": data_str, "ativo": ativo, "preco": preco}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/api/batimento-historico")
def batimento_historico(payload: dict):
    """Recalcula a cota de um dia especifico usando precos ja salvos no banco."""
    try:
        data_str = payload.get("data")
        if not data_str:
            raise HTTPException(400, "data obrigatoria")
        data_obj = date.fromisoformat(data_str)
        conn = get_conn()
        cur  = conn.cursor()
        carteira = get_carteira_vigente(data_obj)
        cur.execute("""
            SELECT cota FROM cotas_diarias
            WHERE data < %s ORDER BY data DESC LIMIT 1
        """, (data_obj,))
        row_ant = cur.fetchone()
        cota_anterior = float(row_ant['cota']) if row_ant else 1.0
        ativos_usd = ATIVOS_USD
        cur.execute("""
            SELECT preco FROM precos_ativos
            WHERE ativo = 'USDBRL' AND data <= %s ORDER BY data DESC LIMIT 1
        """, (data_obj,))
        fx_h = cur.fetchone()
        usdbrl_h = float(fx_h['preco']) if fx_h else None
        cur.execute("""
            SELECT preco FROM precos_ativos
            WHERE ativo = 'USDBRL' AND data < %s ORDER BY data DESC LIMIT 1
        """, (data_obj,))
        fx_a = cur.fetchone()
        usdbrl_a = float(fx_a['preco']) if fx_a else None
        retorno_total = 0.0
        for ativo, peso in carteira.items():
            cur.execute("""
                SELECT preco FROM precos_ativos
                WHERE ativo = %s AND data <= %s ORDER BY data DESC LIMIT 1
            """, (ativo, data_obj))
            ph_row = cur.fetchone()
            cur.execute("""
                SELECT preco FROM precos_ativos
                WHERE ativo = %s AND data < %s ORDER BY data DESC LIMIT 1
            """, (ativo, data_obj))
            pa_row = cur.fetchone()
            if not ph_row or not pa_row:
                continue
            ph = float(ph_row['preco'])
            pa = float(pa_row['preco'])
            if pa <= 0:
                continue
            if ativo in ativos_usd and usdbrl_h and usdbrl_a and usdbrl_a > 0:
                ret = (ph * usdbrl_h) / (pa * usdbrl_a) - 1
            else:
                ret = ph / pa - 1
            retorno_total += peso * ret
        nova_cota = round(cota_anterior * (1 + retorno_total), 10)
        pl_novo   = round(nova_cota * 10_000_000, 2)
        cur.execute("""
            INSERT INTO cotas_diarias (data, cota, retorno_dia, pl)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (data) DO UPDATE
            SET cota=EXCLUDED.cota, retorno_dia=EXCLUDED.retorno_dia, pl=EXCLUDED.pl
        """, (data_obj, nova_cota, retorno_total, pl_novo))
        conn.commit()
        cur.close()
        conn.close()
        return {"data": data_str, "cota": nova_cota, "retorno": retorno_total, "pl": pl_novo}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))

# ─────────────────────────────────────────────
# CALENDÁRIO (feriados nacionais, padrão ANBIMA)
# ─────────────────────────────────────────────
ANCORA_HISTORICO = date(2026, 11, 18)   # antes disso o histórico não é recalculado (CLAUDE.md, regra 4)


def _pascoa(ano: int) -> date:
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = (h + l - 7 * m + 114) % 31 + 1
    return date(ano, mes, dia)


_feriados_cache: dict = {}


def feriados_br(ano: int) -> dict:
    """Feriados nacionais (calendário ANBIMA): {data: nome}."""
    if ano not in _feriados_cache:
        p = _pascoa(ano)
        f = {
            date(ano, 1, 1): "Confraternização Universal",
            p - timedelta(days=48): "Carnaval",
            p - timedelta(days=47): "Carnaval",
            p - timedelta(days=2): "Sexta-feira Santa",
            date(ano, 4, 21): "Tiradentes",
            date(ano, 5, 1): "Dia do Trabalho",
            p + timedelta(days=60): "Corpus Christi",
            date(ano, 9, 7): "Independência",
            date(ano, 10, 12): "Nossa Senhora Aparecida",
            date(ano, 11, 2): "Finados",
            date(ano, 11, 15): "Proclamação da República",
            date(ano, 12, 25): "Natal",
        }
        if ano >= 2024:
            f[date(ano, 11, 20)] = "Consciência Negra"
        _feriados_cache[ano] = f
    return _feriados_cache[ano]


def dia_util(d: date) -> bool:
    return d.weekday() < 5 and d not in feriados_br(d.year)


def ultimo_dia_util(ate: date) -> date:
    d = ate
    while not dia_util(d):
        d -= timedelta(days=1)
    return d


def agora_sp() -> datetime:
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/Sao_Paulo")).replace(tzinfo=None)
    except Exception:
        return datetime.utcnow() - timedelta(hours=3)


# ─────────────────────────────────────────────
# PREÇO OFICIAL DOS TESOUROS (Tesouro Transparente, PU Base Manhã)
#   Planilha pública com o histórico diário de todos os títulos do Tesouro Direto.
#   Sai com um dia útil de atraso (o PU de hoje aparece amanhã).
# ─────────────────────────────────────────────
TD_CSV_URL = (
    "https://www.tesourotransparente.gov.br/ckan/dataset/df56aa42-484a-4a59-8184-7676580c81e3/"
    "resource/796d2059-14e9-44e3-80c9-2d9e30b405c1/download/PrecoTaxaTesouroDireto.csv"
)
# ativo no banco -> (Tipo Titulo, vencimento) na planilha
#   A "NTN-B 2029" do fundo é acompanhada pelo Tesouro IPCA+ 2029 (o Tesouro Direto não tem
#   NTN-B 2029 com cupom). É a série que o banco seguia até out/25 e de novo desde 08/11/2026.
TD_TITULOS = {
    "LFT 2031":   ("Tesouro Selic", date(2031, 3, 1)),
    "NTN-B 2029": ("Tesouro IPCA+", date(2029, 5, 15)),
    "NTN-B 2035": ("Tesouro IPCA+ com Juros Semestrais", date(2035, 5, 15)),
}
_td_cache: dict = {"quando": None, "precos": None}


def td_precos_oficiais(forcar: bool = False) -> dict:
    """{ativo: {date: PU}} dos títulos de TD_TITULOS. Cache de 3 horas."""
    agora = datetime.utcnow()
    if (not forcar and _td_cache["precos"] is not None
            and agora - _td_cache["quando"] < timedelta(hours=3)):
        return _td_cache["precos"]
    precos = {a: {} for a in TD_TITULOS}
    try:
        r = requests.get(TD_CSV_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
        r.raise_for_status()
        texto = r.content.decode("utf-8", errors="replace")
        alvo = {(tipo, venc.strftime("%d/%m/%Y")): ativo for ativo, (tipo, venc) in TD_TITULOS.items()}
        for linha in texto.splitlines()[1:]:
            c = linha.split(";")
            if len(c) < 8:
                continue
            ativo = alvo.get((c[0], c[1]))
            if not ativo:
                continue
            try:
                d = datetime.strptime(c[2], "%d/%m/%Y").date()
                if d < date(2025, 1, 1):
                    continue
                precos[ativo][d] = float(c[7].replace(".", "").replace(",", "."))
            except ValueError:
                continue
        _td_cache.update(quando=agora, precos=precos)
        logger.info("Tesouro Transparente: " + ", ".join(
            f"{a} até {max(v) if v else '-'}" for a, v in precos.items()))
    except Exception as e:
        logger.warning(f"Tesouro Transparente indisponível: {e}")
        if _td_cache["precos"] is not None:
            return _td_cache["precos"]
    return precos


# ─────────────────────────────────────────────
# SAÚDE DOS DADOS
#   Confere a base depois do batimento. "pontos" = o que merece atenção a partir da âncora
#   (18/11/2026); "historico" = o que já existe antes dela (não se recalcula, só fica registrado).
# ─────────────────────────────────────────────
SALTO_COTA = 0.02          # variação diária da cota acima de 2%
DIF_TESOURO = 0.005        # PU do banco 0,5% longe do oficial
PRECO_VELHO_DIAS = 5       # dias corridos sem preço novo
_saude_cache: dict = {"quando": None, "resultado": None}


def _pct(x: float, casas: int = 2) -> str:
    return f"{x*100:+.{casas}f}%".replace(".", ",")


_MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def _br(d) -> str:
    return d.strftime("%d/%m/%Y") if d else "-"


def _mes_br(ym: str) -> str:
    return f"{_MESES[int(ym[5:7]) - 1]}/{ym[:4]}"


def checar_saude() -> dict:
    hoje_dt = agora_sp()
    hoje = hoje_dt.date()
    pontos, historico, checagens = [], [], []

    def add(lista, tipo, msg, data_=None, ativo=None):
        lista.append({"tipo": tipo, "msg": msg, "data": str(data_) if data_ else None, "ativo": ativo})

    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT data, cota, retorno_dia FROM cotas_diarias ORDER BY data")
    cotas = [(r["data"], float(r["cota"]), float(r["retorno_dia"] or 0)) for r in cur.fetchall()]

    # 1. Batimento em dia
    ref = hoje if (dia_util(hoje) and hoje_dt.hour * 60 + hoje_dt.minute >= 18 * 60 + 15) else ultimo_dia_util(hoje - timedelta(days=1))
    ultima = cotas[-1][0] if cotas else None
    ok = ultima is not None and ultima >= ref
    checagens.append({"nome": "Batimento em dia", "ok": ok,
                      "detalhe": f"última cota em {_br(ultima)}" + ("" if ok else f" (esperada a de {_br(ref)})")})
    if not ok:
        add(pontos, "batimento", f"Falta a cota de {_br(ref)}: a última gravada é de {_br(ultima)}.", ref)

    # 2. Saltos de cota, 3. retorno_dia coerente, 4. fim de semana / feriado
    n_salto = n_cal = n_ret = 0
    for i in range(1, len(cotas)):
        d, c, rd = cotas[i]
        r = c / cotas[i - 1][1] - 1
        lista = pontos if d >= ANCORA_HISTORICO else historico
        if abs(r) > SALTO_COTA:
            n_salto += d >= ANCORA_HISTORICO
            add(lista, "salto", f"Cota {_pct(r)} em um dia.", d)
        if d.weekday() >= 5 or d in feriados_br(d.year):
            n_cal += d >= ANCORA_HISTORICO
            nome = "fim de semana" if d.weekday() >= 5 else feriados_br(d.year)[d]
            add(lista, "calendario", f"Cota gravada em dia sem pregão ({nome}).", d)
        if d >= ANCORA_HISTORICO and abs(rd - r) > 1e-6:
            n_ret += 1
            add(pontos, "retorno", f"retorno_dia ({_pct(rd, 4)}) não bate com a cota ({_pct(r, 4)}).", d)
    checagens.append({"nome": "Cota sem saltos acima de 2%", "ok": n_salto == 0,
                      "detalhe": f"{n_salto} desde a âncora"})
    checagens.append({"nome": "Sem cota em fim de semana ou feriado", "ok": n_cal == 0,
                      "detalhe": f"{n_cal} desde a âncora"})
    checagens.append({"nome": "Retorno diário coerente com a cota", "ok": n_ret == 0,
                      "detalhe": f"{n_ret} divergências desde a âncora"})

    # Dias úteis sem cota desde a âncora
    datas = {d for d, _, _ in cotas}
    d, faltam = ANCORA_HISTORICO, []
    while ultima and d < ultima:
        if dia_util(d) and d not in datas:
            faltam.append(d)
        d += timedelta(days=1)
    for d in faltam:
        add(pontos, "lacuna", "Dia útil sem cota.", d)
    checagens.append({"nome": "Nenhum dia útil sem cota", "ok": not faltam,
                      "detalhe": f"{len(faltam)} desde a âncora"})

    # 5. Preços dos ativos da carteira vigente
    carteira = get_carteira_vigente(ultima or hoje)
    velhos = []
    for ativo in sorted(carteira):
        cur.execute("SELECT data FROM precos_ativos WHERE ativo=%s ORDER BY data DESC LIMIT 1", (ativo,))
        r = cur.fetchone()
        if not r:
            velhos.append(ativo)
            add(pontos, "preco", "Ativo da carteira sem nenhum preço no banco.", None, ativo)
        elif ultima and (ultima - r["data"]).days > PRECO_VELHO_DIAS:
            velhos.append(ativo)
            add(pontos, "preco", f"Último preço é de {_br(r['data'])}.", r["data"], ativo)
    checagens.append({"nome": "Preços da carteira atualizados", "ok": not velhos,
                      "detalhe": f"{len(carteira)} ativos" + (f", sem preço recente: {', '.join(velhos)}" if velhos else "")})

    # 5b. Câmbio dos derivativos marcados a mercado
    fx_velhos = []
    for par in sorted({x for p in DERIVATIVOS_FX if not p.get("saida") for x in (p["par"], p["conv"]) if x}):
        cur.execute("SELECT data FROM precos_ativos WHERE ativo=%s ORDER BY data DESC LIMIT 1", (par,))
        r = cur.fetchone()
        if not r or (ultima and (ultima - r["data"]).days > PRECO_VELHO_DIAS):
            fx_velhos.append(par)
            add(pontos, "cambio", "Câmbio de derivativo sem preço recente" + (f" (último em {_br(r['data'])})." if r else "."),
                r["data"] if r else None, par)
    checagens.append({"nome": "Câmbio dos derivativos atualizado", "ok": not fx_velhos,
                      "detalhe": (f"sem preço recente: {', '.join(fx_velhos)}" if fx_velhos else
                                  f"{sum(1 for p in DERIVATIVOS_FX if not p.get('saida'))} posições abertas")})

    # 6. Tesouros contra o PU oficial (Tesouro Transparente)
    oficiais = td_precos_oficiais()
    difs, sem_oficial = [], 0
    for ativo in TD_TITULOS:
        if ativo not in carteira:
            continue
        of = oficiais.get(ativo) or {}
        if not of:
            sem_oficial += 1
            continue
        cur.execute("""SELECT data, preco FROM precos_ativos WHERE ativo=%s AND data >= %s
                       ORDER BY data""", (ativo, ANCORA_HISTORICO))
        pior = None
        for r in cur.fetchall():
            pu = of.get(r["data"])
            if pu:
                dif = float(r["preco"]) / pu - 1
                if pior is None or abs(dif) > abs(pior[1]):
                    pior = (r["data"], dif)
        if pior and abs(pior[1]) > DIF_TESOURO:
            difs.append(ativo)
            add(pontos, "tesouro", f"PU do banco {_pct(pior[1])} longe do oficial do Tesouro "
                                   f"(maior diferença desde a âncora).", pior[0], ativo)
    ok = not difs and sem_oficial == 0
    checagens.append({"nome": "Tesouros batem com o PU oficial", "ok": ok,
                      "detalhe": ("planilha do Tesouro indisponível agora" if sem_oficial else
                                  (f"divergem mais de 0,5%: {', '.join(difs)}" if difs else
                                   "diferença abaixo de 0,5%"))})

    # 7. CDI
    cur.execute("SELECT mes FROM cdi_mensal")
    meses = {str(r["mes"])[:7] for r in cur.fetchall()}
    atual = f"{hoje.year:04d}-{hoje.month:02d}"
    a, m = (hoje.year - 1, 12) if hoje.month == 1 else (hoje.year, hoje.month - 1)
    anterior = f"{a:04d}-{m:02d}"
    falta = [x for x in (anterior, atual) if x not in meses and not (x == atual and hoje.day <= 3)]
    checagens.append({"nome": "CDI atualizado", "ok": not falta,
                      "detalhe": "falta " + ", ".join(_mes_br(x) for x in falta) if falta else f"até {_mes_br(atual)}"})
    for x in falta:
        add(pontos, "cdi", f"CDI de {_mes_br(x)} não está no banco.", None)

    cur.close()
    conn.close()
    return {
        "atualizado": hoje_dt.strftime("%Y-%m-%d %H:%M"),
        "status": "ok" if not pontos else "atencao",
        "n_pontos": len(pontos),
        "ancora": str(ANCORA_HISTORICO),
        "checagens": checagens,
        "pontos": pontos,
        "historico": historico,
    }


def atualizar_saude():
    try:
        res = checar_saude()
        _saude_cache.update(quando=datetime.utcnow(), resultado=res)
        logger.info(f"Saúde dos dados: {res['status']} ({res['n_pontos']} pontos)")
        return res
    except Exception as e:
        logger.error(f"Saúde dos dados falhou: {e}")
        return None


@app.get("/api/saude")
def api_saude(forcar: bool = False):
    """Saúde dos dados: checagens da base (cota, calendário, preços, Tesouros, CDI)."""
    c = _saude_cache
    if forcar or c["resultado"] is None or datetime.utcnow() - c["quando"] > timedelta(minutes=10):
        if atualizar_saude() is None and c["resultado"] is None:
            raise HTTPException(500, "não foi possível checar a base agora")
    return c["resultado"]


# ─────────────────────────────────────────────
# CUPOM DAS NTN-B (juros semestrais: 6% a.a. sobre o VNA, pagos em 15/05 e 15/11)
#   VNA = 1000 em 15/07/2000, corrigido todo dia 15 pelo IPCA do mês anterior (BCB, série 433).
# ─────────────────────────────────────────────
NTNB_COM_CUPOM = {"NTN-B 2035"}   # a "NTN-B 2029" segue o Tesouro IPCA+ 2029, que não paga cupom
CUPOM_SEMESTRAL = 1.06 ** 0.5 - 1
_ipca_cache: dict = {"quando": None, "serie": None}


def _ipca_mensal() -> dict:
    agora = datetime.utcnow()
    if _ipca_cache["serie"] is not None and agora - _ipca_cache["quando"] < timedelta(hours=12):
        return _ipca_cache["serie"]
    dados = _bcb_serie(433, date(2000, 6, 1), date.today())
    serie = {(int(x["data"][6:]), int(x["data"][3:5])): float(x["valor"]) for x in dados}
    _ipca_cache.update(quando=agora, serie=serie)
    return serie


def vna_ntnb(dia15: date) -> Optional[float]:
    """VNA da NTN-B no dia 15 de um mês (usa o IPCA do mês anterior)."""
    try:
        ipca = _ipca_mensal()
        v, a, m = 1000.0, 2000, 7
        while (a, m) < (dia15.year, dia15.month):
            v *= 1 + ipca[(a, m)] / 100
            a, m = (a + 1, 1) if m == 12 else (a, m + 1)
        return v
    except Exception as e:
        logger.error(f"VNA NTN-B {dia15}: {e}")
        return None


def cupom_ntnb(ativo: str, de: date, ate: date) -> float:
    """Cupom (R$ por título) pago entre 'de' (exclusive) e 'ate' (inclusive). 0 se não houver."""
    if ativo not in NTNB_COM_CUPOM or not de or not ate:
        return 0.0
    total = 0.0
    for ano in range(de.year, ate.year + 1):
        for mes in (5, 11):
            d = date(ano, mes, 15)
            if de < d <= ate:
                vna = vna_ntnb(d)
                if vna:
                    total += vna * CUPOM_SEMESTRAL
                    logger.info(f"{ativo}: cupom de {d} = R$ {vna * CUPOM_SEMESTRAL:.4f} somado ao retorno")
    return total


# ─────────────────────────────────────────────
# CONCILIAÇÃO DOS TESOUROS
#   O batimento das 18h usa um PU provisório (Selic), porque o oficial só sai no dia seguinte.
#   De manhã, troca os PUs pelos oficiais (só da âncora para frente) e corrige a última cota,
#   ajustando apenas a parte do retorno que vem dos Tesouros (ajustes manuais são preservados).
# ─────────────────────────────────────────────
def conciliar_tesouro() -> dict:
    oficiais = td_precos_oficiais(forcar=True)
    if not any(oficiais.values()):
        return {"ok": False, "msg": "planilha do Tesouro indisponível"}
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT data, cota, retorno_dia FROM cotas_diarias ORDER BY data DESC LIMIT 2")
    ult = cur.fetchall()
    if len(ult) < 2:
        cur.close(); conn.close()
        return {"ok": False, "msg": "sem cotas"}
    d, cota_d, ret_d = ult[0]["data"], float(ult[0]["cota"]), float(ult[0]["retorno_dia"] or 0)
    carteira = get_carteira_vigente(d)

    def precos_de(ativo):
        cur.execute("""SELECT data, preco, fonte FROM precos_ativos
                       WHERE ativo=%s AND data <= %s ORDER BY data DESC LIMIT 2""", (ativo, d))
        return cur.fetchall()

    def ret_tesouro(rows):
        if len(rows) < 2 or rows[0]["data"] != d:
            return None
        ph, pa = rows[0], rows[1]
        return (float(ph["preco"]) + cupom_ntnb(ativo, pa["data"], ph["data"])) / float(pa["preco"]) - 1

    antes, linhas_antes = {}, {}
    for ativo in TD_TITULOS:
        if ativo in carteira:
            linhas_antes[ativo] = precos_de(ativo)
            antes[ativo] = ret_tesouro(linhas_antes[ativo])

    trocados = []
    for ativo, serie in oficiais.items():
        for dia, pu in sorted(serie.items()):
            if dia < ANCORA_HISTORICO or dia > d:
                continue
            cur.execute("SELECT preco, fonte FROM precos_ativos WHERE ativo=%s AND data=%s", (ativo, dia))
            r = cur.fetchone()
            if r and r["fonte"] == "tesouro_oficial" and abs(float(r["preco"]) - pu) < 0.005:
                continue
            cur.execute("""
                INSERT INTO precos_ativos (data, ativo, preco, fonte) VALUES (%s, %s, %s, 'tesouro_oficial')
                ON CONFLICT (data, ativo) DO UPDATE SET preco = EXCLUDED.preco, fonte = EXCLUDED.fonte
            """, (dia, ativo, pu))
            trocados.append((ativo, str(dia), round(float(r["preco"]), 6) if r else None, pu))

    # Se o PU da última cota ainda é provisório, ele acompanha a troca do PU anterior
    # (mantém o retorno pela Selic; a diferença acumulada no passado não cai num dia só).
    for ativo, rows in linhas_antes.items():
        novo = precos_de(ativo)
        if (len(rows) == 2 and len(novo) == 2 and novo[0]["data"] == d
                and novo[0]["fonte"] != "tesouro_oficial" and rows[1]["data"] == novo[1]["data"]):
            fator = float(novo[1]["preco"]) / float(rows[1]["preco"])
            if abs(fator - 1) > 1e-9:
                pu = round(float(novo[0]["preco"]) * fator, 6)
                cur.execute("UPDATE precos_ativos SET preco=%s WHERE ativo=%s AND data=%s", (pu, ativo, d))
                trocados.append((ativo, str(d), round(float(novo[0]["preco"]), 6), f"{pu} (provisório rebaseado)"))

    delta = 0.0
    for ativo, r_antes in antes.items():
        r_depois = ret_tesouro(precos_de(ativo))
        if r_antes is not None and r_depois is not None:
            delta += carteira[ativo] * (r_depois - r_antes)

    resultado = {"ok": True, "data_cota": str(d), "precos_trocados": len(trocados), "detalhe": trocados[-60:]}
    if abs(delta) > 1e-10:
        novo_ret = ret_d + delta
        nova_cota = round(cota_d * (1 + novo_ret) / (1 + ret_d), 10)
        cur.execute("UPDATE cotas_diarias SET cota=%s, retorno_dia=%s, pl=%s WHERE data=%s",
                    (nova_cota, novo_ret, round(nova_cota * 10_000_000, 2), d))
        resultado.update(cota_antes=cota_d, cota_depois=nova_cota, ajuste_retorno=delta)
        logger.info(f"Conciliação Tesouro {d}: cota {cota_d} -> {nova_cota} (retorno {delta*100:+.4f} p.p.)")
    conn.commit()
    cur.close()
    conn.close()
    return resultado


@app.post("/api/tesouro/conciliar")
def api_conciliar_tesouro():
    """Troca os PUs provisórios dos Tesouros pelos oficiais e corrige a última cota."""
    try:
        return conciliar_tesouro()
    except Exception as e:
        raise HTTPException(500, str(e))


# ─────────────────────────────────────────────
# DERIVATIVOS DE CÂMBIO MARCADOS A MERCADO (desde dez/2026)
#   Entram na cota todo dia, como um ativo: P&L do dia em R$ =
#     ± unidades × (câmbio hoje − câmbio do dia anterior) × conversão para R$
#     + carrego (juro da moeda comprada − juro da moeda vendida, por dia útil)
#   unidades = nocional em moeda estrangeira, fixo desde a entrada
#             (% do PL na data de entrada ÷ preço de entrada).
#   Não ocupam peso na carteira: o retorno deles é somado ao dos ativos.
#   Encerramento: preencher "saida" e "preco_saida" (não lançar P&L à mão: ele já está na cota).
#   Steepener, SONIA e opções continuam fora daqui (P&L lançado no encerramento).
#   juro_base / juro_cotacao: "CDI" (BCB série 12), "IRX" (T-bill 3m, Yahoo ^IRX) ou taxa fixa a.a.
# ─────────────────────────────────────────────
DERIVATIVOS_FX = [
    {"nome": "USD/BRL Long (1ª parte)", "par": "USDBRL", "conv": None, "sinal": +1,
     "unidades": 185_030.67, "entrada": date(2026, 9, 16), "preco_entrada": 5.1524,
     "juro_base": "IRX", "juro_cotacao": "CDI", "saida": None, "preco_saida": None,
     "obs": "8% do PL; preço de entrada = fechamento de 16/09 (a boleta não foi registrada)"},
    {"nome": "USD/BRL Long (aumento)", "par": "USDBRL", "conv": None, "sinal": +1,
     "unidades": 259_815.08, "entrada": date(2026, 10, 26), "preco_entrada": 5.41,
     "juro_base": "IRX", "juro_cotacao": "CDI", "saida": None, "preco_saida": None,
     "obs": "+12% do PL em 26/10 a 5,4100"},
    {"nome": "EUR/BRL vendido", "par": "EURBRL", "conv": None, "sinal": -1,
     "unidades": 83_481.77, "entrada": date(2026, 4, 24), "preco_entrada": 5.824112,
     "juro_base": 0.020, "juro_cotacao": "CDI", "saida": date(2026, 12, 22), "preco_saida": None,
     "obs": "4% do PL que restou após a realização parcial de 06/10 (já lançada); juro do euro 2% a.a. (premissa). Encerrada em 22/12/2026 ao fechamento do dia"},
    {"nome": "MXN/CAD comprado", "par": "MXNCAD", "conv": "CADBRL", "sinal": +1,
     "unidades": 1_271_210.47, "entrada": date(2026, 4, 27), "preco_entrada": 0.078671,
     "juro_base": 0.070, "juro_cotacao": 0.0225, "saida": date(2026, 12, 22), "preco_saida": None,
     "obs": "3% do PL; juros do peso 7% e do dólar canadense 2,25% a.a. (premissas). Encerrada em 22/12/2026 ao fechamento do dia"},
]
_cdi_diario_cache: dict = {"quando": None, "serie": {}}


def _taxa_dia(aa: float) -> float:
    return (1 + aa) ** (1 / 252) - 1


def cdi_diario(d: date) -> float:
    """CDI do dia (decimal, ao dia). Se o dia ainda não saiu no BCB, usa o último disponível."""
    c = _cdi_diario_cache
    if c["quando"] is None or datetime.utcnow() - c["quando"] > timedelta(hours=6) or d not in c["serie"]:
        try:
            dados = _bcb_serie(12, date(d.year - 1, 1, 1), max(d, date.today()))
            c["serie"] = {datetime.strptime(x["data"], "%d/%m/%Y").date(): float(x["valor"]) / 100 for x in dados}
            c["quando"] = datetime.utcnow()
        except Exception as e:
            logger.warning(f"CDI diário indisponível: {e}")
    serie = c["serie"]
    if d in serie:
        return serie[d]
    anteriores = [k for k in serie if k <= d]
    return serie[max(anteriores)] if anteriores else _taxa_dia(0.15)


def _preco_ate(cur, ativo: str, d: date) -> Optional[float]:
    cur.execute("SELECT preco FROM precos_ativos WHERE ativo=%s AND data <= %s ORDER BY data DESC LIMIT 1",
                (ativo, d))
    r = cur.fetchone()
    return float(r["preco"]) if r else None


def _juro_dia(cur, fonte, d: date) -> float:
    if fonte == "CDI":
        return cdi_diario(d)
    if fonte == "IRX":
        irx = _preco_ate(cur, "IRX", d)
        return _taxa_dia((irx if irx else 4.3) / 100)
    return _taxa_dia(float(fonte))


def retorno_cambio(cur, data: date, data_ant: Optional[date], cota_ant: float, posicoes: list = None):
    """Retorno do dia trazido pelos derivativos de câmbio (decimal sobre o PL) e o detalhe por posição."""
    if not data_ant or cota_ant <= 0:
        return 0.0, {}
    pl_ant = cota_ant * 10_000_000
    total, detalhe = 0.0, {}
    for p in (DERIVATIVOS_FX if posicoes is None else posicoes):
        saida = p.get("saida")
        if p["entrada"] > data or (saida and saida <= data_ant):
            continue
        fechou = bool(saida and saida <= data)
        # preco_saida vazio = encerrada ao fechamento do dia da saída
        s_h = p["preco_saida"] if (fechou and p.get("preco_saida")) else _preco_ate(cur, p["par"], data)
        s_a = p["preco_entrada"] if p["entrada"] > data_ant else _preco_ate(cur, p["par"], data_ant)
        conv = _preco_ate(cur, p["conv"], data) if p["conv"] else 1.0
        if s_h is None or s_a is None or conv is None:
            logger.warning(f"{p['nome']}: sem preço de {p['par']} para {data}")
            continue
        pnl = p["sinal"] * p["unidades"] * (s_h - s_a) * conv
        if p["entrada"] <= data_ant and dia_util(data):   # carrego por dia útil com a posição aberta
            pnl += p["sinal"] * p["unidades"] * s_a * conv * (
                _juro_dia(cur, p["juro_base"], data) - _juro_dia(cur, p["juro_cotacao"], data))
        detalhe[p["nome"]] = pnl
        total += pnl
    return total / pl_ant, detalhe


@app.get("/api/derivativos-cambio")
def api_derivativos_cambio():
    """Resultado acumulado de cada derivativo de câmbio desde a entrada (já incluído na cota)."""
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT data, cota FROM cotas_diarias ORDER BY data")
        cotas = [(r["data"], float(r["cota"])) for r in cur.fetchall()]
        if not cotas:
            return {"posicoes": []}
        pl_hoje = cotas[-1][1] * 10_000_000
        saida = []
        for p in DERIVATIVOS_FX:
            acum = 0.0
            for i in range(1, len(cotas)):
                d, d_ant = cotas[i][0], cotas[i - 1][0]
                if d < p["entrada"] or (p.get("saida") and p["saida"] <= d_ant):
                    continue
                _, det = retorno_cambio(cur, d, d_ant, cotas[i - 1][1], [p])
                acum += det.get(p["nome"], 0.0)
            saida.append({
                "nome": p["nome"], "par": p["par"], "lado": "comprado" if p["sinal"] > 0 else "vendido",
                "entrada": str(p["entrada"]), "preco_entrada": p["preco_entrada"],
                "preco_atual": p.get("preco_saida") or _preco_ate(cur, p["par"], min(p["saida"], cotas[-1][0]) if p.get("saida") else cotas[-1][0]),
                "encerrado": bool(p.get("saida")), "resultado_brl": round(acum, 2),
                "resultado_pct_pl": round(acum / pl_hoje, 6), "obs": p.get("obs"),
            })
        cur.close()
        conn.close()
        return {"data": str(cotas[-1][0]), "posicoes": saida,
                "total_brl": round(sum(x["resultado_brl"] for x in saida), 2),
                "total_pct_pl": round(sum(x["resultado_pct_pl"] for x in saida), 6)}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.on_event("startup")
def startup():
    if DATABASE_URL:
        init_db()
        scheduler = BackgroundScheduler(timezone="America/Sao_Paulo")
        scheduler.add_job(run_batimento, "cron", hour=18, minute=0)
        scheduler.add_job(atualizar_cdi, "cron", hour=18, minute=30)
        scheduler.add_job(atualizar_saude, "cron", hour=18, minute=45)  # depois do batimento e do CDI
        scheduler.add_job(conciliar_tesouro, "cron", hour=10, minute=0)   # PU oficial de ontem
        scheduler.add_job(conciliar_tesouro, "cron", hour=17, minute=40)  # de novo, antes do batimento
        import threading
        threading.Thread(target=atualizar_cdi, daemon=True).start()  # uma vez ao subir
        scheduler.start()
        logger.info("Scheduler started — batimento às 18h todo dia útil")


@app.post("/api/batimento")
def api_batimento(data_str: Optional[str] = None):
    data = date.fromisoformat(data_str) if data_str else date.today()
    result = run_batimento(data)
    if result is None:
        return {"msg": "fim de semana ignorado"}
    return result


COTA_INICIAL_FUNDO = 1.0   # cota de lançamento do fundo (abr/2025)


@app.get("/api/metricas")
def get_metricas():
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT data, cota, retorno_dia, pl FROM cotas_diarias ORDER BY data")
        rows = cur.fetchall()
        if not rows:
            return {}
        cota_ini = float(rows[0]["cota"])
        cota_atu = float(rows[-1]["cota"])
        # Desde o início do fundo (cota 1,00 em abr/2025): a 1ª cota do banco (30/04/2025) já inclui abril
        ret_total = cota_atu / COTA_INICIAL_FUNDO - 1
        rets = [float(r["retorno_dia"]) for r in rows if r["retorno_dia"]]
        vol = (sum((r - sum(rets)/len(rets))**2 for r in rets) / max(len(rets)-1,1))**0.5 * (252**0.5) if rets else 0
        # Drawdown
        peak = cota_ini
        max_dd = 0.0
        peak_date = str(rows[0]["data"])
        for r in rows:
            c = float(r["cota"])
            if c > peak:
                peak = c
                peak_date = str(r["data"])
            dd = (c - peak) / peak if peak > 0 else 0
            if dd < max_dd:
                max_dd = dd
        # Monthly returns — correto
        # Para cada mes, pega a primeira e ultima cota e calcula retorno
        monthly = {}
        cdi_monthly = {}
        cur.execute("SELECT mes, taxa FROM cdi_mensal ORDER BY mes")
        for row in cur.fetchall():
            cdi_monthly[str(row["mes"])[:7]] = float(row["taxa"])

        # Agrupa cotas por mes
        from collections import defaultdict
        cotas_por_mes = defaultdict(list)
        for r in rows:
            mes = str(r["data"])[:7]
            cotas_por_mes[mes].append(float(r["cota"]))

        # Calcula retorno de cada mes: ultima_cota / primeira_cota - 1
        # Mas para mes nao-inicial, referencia e a ultima cota do mes anterior
        meses_ord = sorted(cotas_por_mes.keys())
        for i, mes in enumerate(meses_ord):
            cotas = cotas_por_mes[mes]
            if not cotas:
                continue
            cota_fim = cotas[-1]
            if i == 0:
                # Primeiro mes: base = cota inicial do fundo (1,00)
                cota_ini = COTA_INICIAL_FUNDO
            else:
                # Meses seguintes: usa ultima cota do mes anterior
                mes_ant = meses_ord[i-1]
                cota_ini = cotas_por_mes[mes_ant][-1]
            if cota_ini > 0:
                monthly[mes] = cota_fim / cota_ini - 1

        cur.close()
        conn.close()
        return {
            "cota_atual": cota_atu,
            "ret_total": ret_total,
            "vol_anual": vol,
            "max_dd": max_dd,
            "peak_date": peak_date,
            "pl_atual": float(rows[-1]["pl"]) if rows[-1]["pl"] else cota_atu * 10_000_000,
            "data_atual": str(rows[-1]["data"]),
            "monthly": monthly,
            "cdi_monthly": cdi_monthly,
        }
    except Exception as e:
        raise HTTPException(500, str(e))


@app.get("/api/cotas")
def get_cotas(limit: int = 500):
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT data, cota, retorno_dia, pl FROM cotas_diarias ORDER BY data DESC LIMIT %s", (limit,))
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return [{"data": str(r["data"]), "cota": float(r["cota"]),
                 "retorno_dia": float(r["retorno_dia"]) if r["retorno_dia"] else 0,
                 "pl": float(r["pl"]) if r["pl"] else None} for r in rows]
    except Exception as e:
        raise HTTPException(500, str(e))


@app.get("/api/cota/hoje")
def get_cota_hoje():
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT data, cota, retorno_dia, pl FROM cotas_diarias ORDER BY data DESC LIMIT 1")
        r = cur.fetchone()
        cur.close()
        conn.close()
        if not r:
            return {}
        return {"data": str(r["data"]), "cota": float(r["cota"]),
                "retorno_dia": float(r["retorno_dia"]) if r["retorno_dia"] else 0}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.get("/api/precos/{ativo}")
def get_precos(ativo: str, limit: int = 30):
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT data, preco, fonte FROM precos_ativos
            WHERE ativo = %s ORDER BY data DESC LIMIT %s
        """, (ativo, limit))
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return [{"data": str(r["data"]), "preco": float(r["preco"]),
                 "fonte": r["fonte"]} for r in rows]
    except Exception as e:
        raise HTTPException(500, str(e))


# ─────────────────────────────────────────────
# NOTÍCIAS dos ativos da carteira (aba Gestão → Notícias do Hub)
# ─────────────────────────────────────────────
_noticias_cache: dict = {"ts": 0.0, "dados": None}
NOTICIAS_TTL = 30 * 60  # segundos


def _noticias_yahoo(ticker: str, qtd: int = 8) -> list:
    """Notícias recentes de um ticker pela busca do Yahoo Finance."""
    r = requests.get(
        "https://query2.finance.yahoo.com/v1/finance/search",
        params={"q": ticker, "quotesCount": 0, "newsCount": qtd},
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=10,
    )
    r.raise_for_status()
    return r.json().get("news") or []


# Ativos sem notícias no Yahoo: busca no Google Notícias (português).
# chave = rótulo exibido no Hub; ativos = quando qualquer um deles está na carteira, a busca entra.
NOTICIAS_BR = {
    "BOVA11":  {"ativos": {"BOVA11"}, "busca": "Ibovespa"},
    "Tesouro": {"ativos": {"LFT 2031", "NTN-B 2029", "NTN-B 2035", "LTN 2032"},
                "busca": '"Tesouro Direto" OR "títulos públicos" OR "juros futuros"'},
}


def _noticias_google(busca: str, qtd: int = 8) -> list:
    """Notícias recentes do Google Notícias (RSS, Brasil, português), já no formato do Yahoo."""
    import xml.etree.ElementTree as ET
    from email.utils import parsedate_to_datetime
    r = requests.get(
        "https://news.google.com/rss/search",
        params={"q": busca + " when:7d", "hl": "pt-BR", "gl": "BR", "ceid": "BR:pt-419"},
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=10,
    )
    r.raise_for_status()
    out = []
    for item in ET.fromstring(r.content).iter("item"):
        titulo = (item.findtext("title") or "").strip()
        fonte = (item.findtext("source") or "").strip()
        if fonte and titulo.endswith(" - " + fonte):
            titulo = titulo[: -len(" - " + fonte)].strip()
        try:
            ts = int(parsedate_to_datetime(item.findtext("pubDate")).timestamp())
        except Exception:
            ts = 0
        out.append({"uuid": item.findtext("guid") or item.findtext("link"), "title": titulo,
                    "publisher": fonte, "link": item.findtext("link") or "", "providerPublishTime": ts})
    out.sort(key=lambda n: n["providerPublishTime"], reverse=True)
    return out[:qtd]


@app.get("/api/noticias")
def get_noticias(limite: int = 40):
    """
    Notícias recentes dos ativos da carteira vigente: Yahoo Finance para os ativos com ticker lá;
    Google Notícias (em português) para BOVA11 e Tesouro (NOTICIAS_BR).
    Resposta: {"atualizado": ISO, "itens": [{ativo, ticker, titulo, fonte, link, data, ts}], "falhas": [ativo]}
    Cache de 30 min para não bater no Yahoo a cada visita.
    """
    import time
    agora = time.time()
    if _noticias_cache["dados"] and agora - _noticias_cache["ts"] < NOTICIAS_TTL:
        d = _noticias_cache["dados"]
        return {**d, "itens": d["itens"][:limite]}

    nome_para_ticker = {v: k for k, v in YAHOO_TICKERS.items()}
    carteira = get_carteira_vigente(date.today())
    na_carteira = {a for a, p in carteira.items() if p > 0}
    buscas = []  # (rótulo, ticker, função)
    for rotulo, cfg in NOTICIAS_BR.items():
        if cfg["ativos"] & na_carteira:
            buscas.append((rotulo, "", lambda b=cfg["busca"]: _noticias_google(b)))
    for ativo, _ in sorted(carteira.items(), key=lambda x: -x[1]):
        if ativo in na_carteira and ativo in nome_para_ticker and ativo not in NOTICIAS_BR:
            buscas.append((ativo, nome_para_ticker[ativo], lambda t=nome_para_ticker[ativo]: _noticias_yahoo(t)))

    itens, vistos, falhas = [], set(), []
    for ativo, ticker, buscar in buscas:
        try:
            noticias = buscar()
        except Exception as e:
            logger.warning(f"noticias: falhou {ativo}: {e}")
            falhas.append(ativo)
            continue
        for n in noticias:
            chave = n.get("uuid") or n.get("link")
            titulo = (n.get("title") or "").strip()
            if not chave or not titulo or chave in vistos:
                continue
            vistos.add(chave)
            ts = int(n.get("providerPublishTime") or 0)
            itens.append({
                "ativo": ativo,
                "ticker": ticker,
                "titulo": titulo,
                "fonte": n.get("publisher") or "",
                "link": n.get("link") or "",
                "data": datetime.utcfromtimestamp(ts).isoformat() + "Z" if ts else None,
                "ts": ts,
            })
    itens.sort(key=lambda x: x["ts"], reverse=True)
    dados = {"atualizado": datetime.utcnow().isoformat() + "Z", "itens": itens, "falhas": falhas}
    if itens:
        _noticias_cache.update(ts=agora, dados=dados)
    return {**dados, "itens": itens[:limite]}


@app.get("/ping")
def ping():
    """Keep-alive para Render free tier."""
    return {"pong": True}



@app.post("/api/cota-manual")
def inserir_cota_manual(payload: dict):
    """Insere ou sobrescreve uma cota manualmente (ex: ajuste de P&L de derivativo)."""
    try:
        data_str  = payload.get("data")
        cota      = payload.get("cota")
        retorno   = payload.get("retorno_dia")
        pl        = payload.get("pl")
        if not data_str or cota is None:
            raise HTTPException(400, "data e cota sao obrigatorios")
        conn = get_conn()
        cur  = conn.cursor()
        cur.execute("""
            INSERT INTO cotas_diarias (data, cota, retorno_dia, pl)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (data) DO UPDATE
            SET cota=EXCLUDED.cota,
                retorno_dia=EXCLUDED.retorno_dia,
                pl=EXCLUDED.pl
        """, (data_str, float(cota),
              float(retorno) if retorno is not None else None,
              float(pl) if pl is not None else float(cota) * 10_000_000))
        conn.commit()
        cur.close()
        conn.close()
        return {"ok": True, "data": data_str, "cota": cota}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))

# ─────────────────────────────────────────────
# MIGRAÇÃO (dez/2026) — copia o banco do backend antigo via API
# ─────────────────────────────────────────────
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")
ORIGEM_PADRAO = "https://web-production-5cacc.up.railway.app"


@app.post("/api/admin/importar")
def importar_de_backend_antigo(payload: dict):
    """
    Copia cotas, CDI e preços de outro backend Prospecta (o antigo) para este banco.
    Payload: {"token": ADMIN_TOKEN, "origem": URL opcional, "ativos_extra": [..] opcional}
    Idempotente: pode rodar de novo; sobrescreve pelos valores da origem.
    """
    from urllib.parse import quote
    if not ADMIN_TOKEN or payload.get("token") != ADMIN_TOKEN:
        raise HTTPException(403, "token inválido")
    origem = (payload.get("origem") or ORIGEM_PADRAO).rstrip("/")
    ativos = (set(YAHOO_TICKERS.values())
              | {a for _, c in CARTEIRAS for a in c}
              | {"USDBRL", "EURUSD", "MXNCAD"}
              | set(payload.get("ativos_extra") or []))
    s = requests.Session()

    def baixar(path):
        r = s.get(origem + path, timeout=90)
        r.raise_for_status()
        return r.json()

    cotas = baixar("/api/cotas?limit=100000")
    cdi = baixar("/api/cdi")
    precos = {}
    for a in sorted(ativos):
        try:
            precos[a] = baixar(f"/api/precos/{quote(a)}?limit=100000")
        except Exception as e:
            logger.warning(f"importar: falhou {a}: {e}")

    conn = get_conn()
    cur = conn.cursor()
    for c in cotas:
        cur.execute("""
            INSERT INTO cotas_diarias (data, cota, retorno_dia, pl)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (data) DO UPDATE
            SET cota=EXCLUDED.cota, retorno_dia=EXCLUDED.retorno_dia, pl=EXCLUDED.pl
        """, (c["data"], c["cota"], c.get("retorno_dia"), c.get("pl")))
    for r in cdi:
        cur.execute("""
            INSERT INTO cdi_mensal (mes, taxa) VALUES (%s, %s)
            ON CONFLICT (mes) DO UPDATE SET taxa = EXCLUDED.taxa
        """, (r["mes"], r["taxa"]))
    n_precos = 0
    for a, lista in precos.items():
        for p in lista:
            cur.execute("""
                INSERT INTO precos_ativos (data, ativo, preco, fonte)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (data, ativo) DO UPDATE
                SET preco = EXCLUDED.preco, fonte = EXCLUDED.fonte
            """, (p["data"], a, p["preco"], p.get("fonte")))
            n_precos += 1
    conn.commit()
    cur.close()
    conn.close()
    return {
        "ok": True, "origem": origem,
        "cotas": len(cotas), "cdi": len(cdi), "precos": n_precos,
        "ativos": {a: len(v) for a, v in precos.items() if v},
    }


@app.get("/api/status")
def get_status():
    """Retorna status do sistema e última atualização."""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT data, cota FROM cotas_diarias ORDER BY data DESC LIMIT 1")
    ultima = cur.fetchone()
    cur.execute("SELECT COUNT(*) as total FROM cotas_diarias")
    total = cur.fetchone()
    cur.close()
    conn.close()
    return {
        "status": "ok",
        "ultima_cota": dict(ultima) if ultima else None,
        "total_dias": int(total["total"]) if total else 0,
        "timestamp": datetime.now().isoformat(),
    }
