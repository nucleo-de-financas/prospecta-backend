"""
_comum.py — funções compartilhadas pelos scripts operacionais do Prospecta FIM.
Coloque este arquivo na mesma pasta dos outros scripts.
Rodar no Spyder/PC (o sandbox do Claude não acessa o Railway).
"""
import time
from collections import defaultdict
from datetime import date

import requests

BASE_URL = "https://web-production-9a18564a.up.railway.app"
QTD_COTAS = 10_000_000  # PL = cota × 10M

# Feriados nacionais (B3 fechada). Conferir o calendário B3 a cada ano.
FERIADOS = {
    # 2025
    "2025-01-01","2025-03-03","2025-03-04","2025-04-18","2025-04-21","2025-05-01",
    "2025-06-19","2025-11-20","2025-12-24","2025-12-25","2025-12-31",
    # 2026
    "2026-01-01","2026-02-16","2026-02-17","2026-04-03","2026-04-21","2026-05-01",
    "2026-06-04","2026-09-07","2026-10-12","2026-11-02","2026-11-20","2026-12-24",
    "2026-12-25","2026-12-31",
    # 2027
    "2027-01-01","2027-02-08","2027-02-09","2027-03-26","2027-04-21","2027-05-27",
    "2027-09-07","2027-10-12","2027-11-02","2027-11-15","2027-12-24","2027-12-31",
}


def get(path, timeout=40):
    r = requests.get(BASE_URL + path, timeout=timeout)
    r.raise_for_status()
    return r.json()


def post(path, payload, tentativas=4, timeout=60):
    for i in range(tentativas):
        try:
            return requests.post(BASE_URL + path, json=payload, timeout=timeout)
        except Exception:
            if i == tentativas - 1:
                raise
            time.sleep(3 * (i + 1))


def cotas():
    """Todas as cotas, em ordem crescente de data."""
    return sorted(get("/api/cotas?limit=5000"), key=lambda x: x["data"])


def fechamentos_mensais(lista=None):
    """{'YYYY-MM': (data_ultimo_dia, cota)}"""
    lista = lista or cotas()
    por_mes = defaultdict(list)
    for c in lista:
        por_mes[c["data"][:7]].append(c)
    return {m: (v[-1]["data"], float(v[-1]["cota"])) for m, v in sorted(por_mes.items())}


def confirmar(msg):
    return input(f"{msg} (s/n): ").strip().lower() == "s"


def eh_dia_util(d: str) -> bool:
    return date.fromisoformat(d).weekday() < 5 and d not in FERIADOS
