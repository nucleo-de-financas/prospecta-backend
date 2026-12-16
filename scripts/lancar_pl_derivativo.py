"""
lancar_pl_derivativo.py — lança o P&L (realizado) de um derivativo na cota.

Derivativos NÃO entram no batimento automático: o P&L só aparece na cota
quando é lançado aqui (encerramento ou realização parcial).

Como funciona:
  r = PL_BRL / (cota_do_dia × 10M)
  cota do dia      → cota × (1 + r), retorno_dia → (1+ret_dia)(1+r) − 1
  dias seguintes   → cota × (1 + r)   (reescala; NÃO usa cascata, preserva ajustes)

Regra de data: P&L vai no dia do encerramento; se for feriado/fim de semana,
no ÚLTIMO DIA ÚTIL ANTERIOR.
"""
from _comum import post, cotas, eh_dia_util, confirmar, QTD_COTAS

DATA      = "2026-12-18"     # dia do encerramento (dia útil)
PL_MOEDA  = 15_750.00        # P&L na moeda do contrato (negativo se perda)
FX_BRL    = 1.0              # câmbio p/ BRL (ex.: GBPBRL 7,10; USDBRL 5,40; 1.0 se já em R$)
DESCRICAO = "Exemplo: encerramento SONIA U27"

if not eh_dia_util(DATA):
    raise SystemExit(f"{DATA} não é dia útil — use o último dia útil anterior.")

pl_brl = PL_MOEDA * FX_BRL
todas = cotas()
idx = next((i for i, c in enumerate(todas) if c["data"] == DATA), None)
if idx is None or idx == 0:
    raise SystemExit(f"Sem cota em {DATA} (ou é o primeiro dia). Rode o batimento do dia antes.")

c_ant, c_dia = float(todas[idx-1]["cota"]), float(todas[idx]["cota"])
r = pl_brl / (c_dia * QTD_COTAS)
ret_dia = c_dia / c_ant - 1
print(f"{DESCRICAO}\n  P&L R$ {pl_brl:,.2f}  →  {r*100:+.4f}% do PL")
print(f"  {DATA}: cota {c_dia:.6f} → {c_dia*(1+r):.6f}   ret dia {ret_dia*100:+.4f}% → {((1+ret_dia)*(1+r)-1)*100:+.4f}%")
seguintes = todas[idx+1:]
print(f"  {len(seguintes)} dias seguintes serão reescalados por {(1+r):.6f}")
if not confirmar("Lançar?"):
    raise SystemExit

nova = c_dia * (1 + r)
resp = post("/api/cota-manual", {"data": DATA, "cota": round(nova, 8),
            "retorno_dia": (1 + ret_dia) * (1 + r) - 1, "pl": round(nova * QTD_COTAS, 2)})
print(f"  {'✓' if resp.status_code == 200 else '✗'} {DATA}")
for c in seguintes:
    v = float(c["cota"]) * (1 + r)
    resp = post("/api/cota-manual", {"data": c["data"], "cota": round(v, 8),
                "retorno_dia": float(c["retorno_dia"] or 0), "pl": round(v * QTD_COTAS, 2)})
    print(f"  {'✓' if resp.status_code == 200 else '✗'} {c['data']}  {v:.6f}")
print("Pronto. Registre o P&L e a data em estado_atual_fundo.md (derivativos encerrados).")
