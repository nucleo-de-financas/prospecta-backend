"""
gerar_arrays_hub.py — gera as constantes ESTÁTICAS do Hub a partir do banco.
Rodar no fechamento de todo mês e colar o output no Hub (substituindo as linhas).

O gráfico de barras, o acumulado e o drawdown do Hub usam MONTHLY_FUND /
MONTHLY_CDI / MONTHLY_LABELS fixos no HTML — se não atualizar, o Hub
mostra um acumulado diferente do banco.
"""
from _comum import get, fechamentos_mensais

MESES = ["jan","fev","mar","abr","mai","jun","jul","ago","set","out","nov","dez"]
fech = fechamentos_mensais()
cdi = {r["mes"][:7]: float(r["taxa"]) for r in get("/api/cdi")}

fund, cdis, labels, faltam = [], [], [], []
ant = 1.0
for m, (d, c) in fech.items():
    fund.append(round((c / ant - 1) * 100, 4)); ant = c
    labels.append(f"{MESES[int(m[5:])-1]}/{m[2:4]}")
    if m in cdi:
        cdis.append(round(cdi[m] * 100, 2))
    else:
        cdis.append("null"); faltam.append(m)

print("const MONTHLY_FUND = [" + ",".join(f"{v:.4f}" for v in fund) + "];")
print("const MONTHLY_CDI  = [" + ",".join(str(v) for v in cdis) + "];")
print("const MONTHLY_LABELS = [" + ",".join(f'"{l}"' for l in labels) + "];")
meses = list(fech.keys())
print("\n// MESES_DISPONIVEIS (atribuição):")
print("const MESES_DISPONIVEIS = [" + ",".join(f"'{m}'" for m in meses[1:]) + "];")
print("\n// entradas para MESES_LABELS:")
print(",".join(f"'{m}':'{l}'" for m, l in zip(meses, labels)))
print(f"\nAcumulado: {(ant-1)*100:+.2f}%   último mês ({meses[-1]}) pode ser parcial.")
if faltam:
    print(f"!! CDI faltando no banco para {faltam}. Cadastre: PUT /api/cdi?mes=YYYY-MM&taxa=0.0107")
