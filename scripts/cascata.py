"""
cascata.py — recalcula, em ordem, a cota dos dias a partir de DATA_INICIO
usando /api/batimento-historico (preços do banco + carteira vigente do dia).

ATENÇÃO: o batimento-historico APAGA qualquer ajuste manual do dia
(P&L de derivativo lançado via cota-manual, cota forçada, diluição...).
Nunca rode antes de ANCORA_MINIMA. Para lançar P&L de derivativo use
lancar_pl_derivativo.py (ele reescala os dias seguintes sem cascata).
"""
from _comum import post, cotas, eh_dia_util, confirmar

DATA_INICIO  = "2026-12-01"   # primeiro dia a recalcular
DATA_FIM     = None           # None = até a última cota
INCLUIR_DIAS_FALTANTES = []   # ex: ["2026-12-02"] para criar um dia útil que não tem cota

# Histórico até aqui foi ajustado manualmente (meses oficiais, diluição do IVV, P&Ls).
# Recalcular antes disso DESTRÓI o histórico oficial. Atualize quando fizer novos ajustes.
ANCORA_MINIMA = "2026-11-18"

if DATA_INICIO < ANCORA_MINIMA:
    print(f"!! DATA_INICIO {DATA_INICIO} é anterior à âncora {ANCORA_MINIMA}.")
    if not confirmar("Tem CERTEZA? Isso reescreve histórico oficial"):
        raise SystemExit

todas = cotas()
datas = sorted({c["data"] for c in todas if c["data"] >= DATA_INICIO and (DATA_FIM is None or c["data"] <= DATA_FIM)}
               | set(INCLUIR_DIAS_FALTANTES))
nao_uteis = [d for d in datas if not eh_dia_util(d)]
if nao_uteis:
    print(f"!! Dias não úteis na lista (serão pulados): {nao_uteis}")
datas = [d for d in datas if eh_dia_util(d)]
antes = {c["data"]: float(c["cota"]) for c in todas}
print(f"{len(datas)} dias: {datas[0] if datas else '-'} → {datas[-1] if datas else '-'}")
if not datas or not confirmar("Rodar cascata?"):
    raise SystemExit

for d in datas:
    r = post("/api/batimento-historico", {"data": d})
    if r.status_code in (200, 201):
        res = r.json()
        a = antes.get(d)
        delta = f"  (antes {a:.6f})" if a else "  (novo)"
        print(f"  ✓ {d}  cota {float(res['cota']):.6f}  ret {float(res['retorno'])*100:+.4f}%{delta}")
    else:
        print(f"  ✗ {d}  HTTP {r.status_code}: {r.text[:120]}")
        break
