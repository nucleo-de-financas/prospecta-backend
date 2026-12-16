"""
recalcular_retorno_dia.py — reescreve retorno_dia = cota/cota_anterior − 1
em todos os dias em que está inconsistente. NÃO muda nenhuma cota.

Necessário porque scripts antigos gravaram cota via /api/cota-manual sem
retorno_dia (fica NULL → vol, VaR, % dias positivos e gráficos diários errados).
"""
from _comum import post, cotas, confirmar, QTD_COTAS

todas = cotas()
fix = []
for i in range(1, len(todas)):
    c0, c1 = float(todas[i-1]["cota"]), float(todas[i]["cota"])
    calc = c1 / c0 - 1
    if abs(calc - float(todas[i]["retorno_dia"] or 0)) > 1e-7:
        fix.append((todas[i]["data"], c1, calc))
print(f"{len(fix)} dias a corrigir (cotas permanecem iguais)")
if fix and confirmar("Corrigir?"):
    for k, (d, c, r) in enumerate(fix, 1):
        resp = post("/api/cota-manual", {"data": d, "cota": c, "retorno_dia": r, "pl": round(c * QTD_COTAS, 2)})
        if resp.status_code != 200:
            print(f"  ✗ {d} HTTP {resp.status_code}")
        elif k % 50 == 0:
            print(f"  {k}/{len(fix)}")
    print("Pronto.")
