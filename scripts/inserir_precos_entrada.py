"""
inserir_precos_entrada.py — grava preço de entrada de ativos novos (rebalance)
e checa se o preço é da MESMA série/moeda que o banco já usa para o ativo.

Regras:
  - Ativo em ATIVOS_USD (main.py) → preço em DÓLAR do ticker americano (IVV, não IVVB11).
  - BOVA11 → preço do ETF BOVA11 em R$, NÃO os pontos do Ibovespa.
  - Preço manual (fonte 'manual') nunca é sobrescrito pelo job das 18h.
"""
from _comum import get, post, confirmar

ENTRADAS = {
    # "ATIVO": ("YYYY-MM-DD", preco),
    "TTWO": ("2026-11-19", 212.64),
}

for ativo, (d, preco) in ENTRADAS.items():
    hist = sorted(get(f"/api/precos/{ativo}?limit=10"), key=lambda x: x["data"])
    ref = [p for p in hist if p["data"] <= d]
    if ref:
        ult = ref[-1]
        razao = preco / ult["preco"]
        aviso = "  ← DIFERENÇA >20%: moeda/série errada?" if not 0.8 < razao < 1.2 else ""
        print(f"{ativo}: banco {ult['data']} = {ult['preco']:.2f} [{ult['fonte']}] | novo {preco:.2f}{aviso}")
    else:
        print(f"{ativo}: sem histórico no banco | novo {preco:.2f} (confira se o ticker está no YAHOO_TICKERS)")

if confirmar("Gravar preços?"):
    for ativo, (d, preco) in ENTRADAS.items():
        r = post("/api/preco-manual", {"data": d, "ativo": ativo, "preco": preco, "fonte": "manual"})
        print(f"  {'✓' if r.status_code == 200 else '✗'} {ativo} {d} {preco}")
