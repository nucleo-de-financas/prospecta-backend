"""
conferir_serie_ativo.py — compara a série de preços de UM ativo no banco
com o Yahoo Finance e (opcional) corrige os dias divergentes.
Não mexe em cotas. Depois de corrigir preços, decida se precisa de cascata.

Foi assim que se resolveu o caso do IVV (banco misturando IVV em US$ com IVVB11 em R$).
"""
from datetime import date, timedelta
import yfinance as yf
from _comum import get, post, confirmar

ATIVO   = "IVV"          # nome interno no banco
TICKER  = "IVV"          # ticker do Yahoo (ver YAHOO_TICKERS no main.py)
DESDE   = "2026-10-01"
TOLER   = 0.03           # 3% de diferença = divergente

df = yf.download(TICKER, start=DESDE, end=str(date.today() + timedelta(days=1)),
                 auto_adjust=False, progress=False)
raw = df["Close"]
if hasattr(raw, "columns"):      # yfinance novo devolve MultiIndex
    raw = raw.iloc[:, 0]
ref = {str(k.date()): float(v) for k, v in raw.dropna().items()}

def ref_em(d):
    dt = date.fromisoformat(d)
    for k in range(7):
        x = str(dt - timedelta(days=k))
        if x in ref:
            return ref[x]

banco = sorted([p for p in get(f"/api/precos/{ATIVO}?limit=2000") if p["data"] >= DESDE], key=lambda x: x["data"])
corrigir = []
for p in banco:
    y = ref_em(p["data"])
    if y is None:
        continue
    diff = p["preco"] / y - 1
    flag = "  ← DIVERGE" if abs(diff) > TOLER else ""
    print(f"  {p['data']}  banco {p['preco']:10.2f} [{p['fonte']:7s}]  yahoo {y:10.2f}  {diff*100:+6.1f}%{flag}")
    if flag:
        corrigir.append((p["data"], y))

print(f"\n{len(corrigir)} dias divergentes")
if corrigir and confirmar("Sobrescrever com o Yahoo?"):
    for d, y in corrigir:
        r = post("/api/preco-manual", {"data": d, "ativo": ATIVO, "preco": round(y, 4), "fonte": "manual"})
        print(f"  {'✓' if r.status_code == 200 else '✗'} {d} {y:.2f}")
