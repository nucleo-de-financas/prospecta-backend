"""
diagnostico.py — fotografia do banco. SÓ LÊ, não altera nada.
Rode SEMPRE antes de qualquer correção e cole o output para o Claude.
"""
from _comum import get, cotas, fechamentos_mensais, FERIADOS
from datetime import date

todas = cotas()
print("=" * 70); print("  FECHAMENTOS MENSAIS"); print("=" * 70)
ant = 1.0
for m, (d, c) in fechamentos_mensais(todas).items():
    print(f"  {m}  {d}  cota {c:.6f}  mês {(c/ant-1)*100:+7.3f}%  acum {(c-1)*100:+7.2f}%")
    ant = c

print("\n" + "=" * 70); print("  ÚLTIMOS 15 DIAS"); print("=" * 70)
for i in range(max(1, len(todas) - 15), len(todas)):
    c0, c1 = float(todas[i-1]["cota"]), float(todas[i]["cota"])
    calc = c1 / c0 - 1
    gravado = float(todas[i]["retorno_dia"] or 0)
    flag = "  ← retorno_dia diverge" if abs(calc - gravado) > 1e-6 else ""
    print(f"  {todas[i]['data']}  cota {c1:.6f}  ret {calc*100:+.4f}%{flag}")

print("\n" + "=" * 70); print("  ALERTAS"); print("=" * 70)
ruins = [c["data"] for c in todas if date.fromisoformat(c["data"]).weekday() >= 5 or c["data"] in FERIADOS]
print(f"  Cotas em fim de semana/feriado: {ruins if ruins else 'nenhuma'}")
saltos = []
for i in range(1, len(todas)):
    r = float(todas[i]["cota"]) / float(todas[i-1]["cota"]) - 1
    if abs(r) > 0.02:
        saltos.append((todas[i]["data"], r))
print(f"  Dias com |retorno| > 2%: {len(saltos)}")
for d, r in saltos[-10:]:
    print(f"     {d}  {r*100:+.3f}%")
diverg = sum(1 for i in range(1, len(todas))
             if abs(float(todas[i]["cota"])/float(todas[i-1]["cota"]) - 1 - float(todas[i]["retorno_dia"] or 0)) > 1e-6)
print(f"  Dias com retorno_dia inconsistente com a cota: {diverg}  (corrigir com recalcular_retorno_dia.py)")

print("\n" + "=" * 70); print("  CARTEIRA VIGENTE (backend) + ÚLTIMOS PREÇOS"); print("=" * 70)
cart = get("/api/carteira")
itens = [(x["ativo"], x["peso"]) for x in cart.get("posicoes", [])]
soma = 0
for ativo, peso in itens:
    try:
        soma += float(peso)
        pr = get(f"/api/precos/{ativo}?limit=6")
        pr = sorted(pr, key=lambda x: x["data"])
        serie = "  ".join(f"{p['preco']:.2f}" for p in pr[-4:])
        pulos = [abs(pr[i]["preco"]/pr[i-1]["preco"] - 1) for i in range(1, len(pr)) if pr[i-1]["preco"]]
        flag = "  ← SALTO >15% (série misturada?)" if pulos and max(pulos) > 0.15 else ""
        print(f"  {ativo:12s} {float(peso)*100:5.1f}%  últ: {pr[-1]['data'] if pr else '—'}  [{serie}]{flag}")
    except Exception as e:
        print(f"  {ativo:12s} erro: {e}")
print(f"  Soma dos pesos: {soma*100:.2f}%  {'OK' if abs(soma-1) < 1e-6 else '← NÃO SOMA 100%'}")
