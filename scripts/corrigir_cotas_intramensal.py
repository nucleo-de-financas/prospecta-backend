"""
corrigir_cotas_intramensal.py — alinha as cotas DIÁRIAS de abr/25–mai/26 aos fechamentos
mensais oficiais (que já estão no banco e NÃO mudam). Depois regrava retorno_dia
(cota/cota_anterior − 1) em toda a série.

JÁ FOI RODADO em 18/12/2026, com aprovação do gestor (Bruno Clini). Não rode de novo: a série
já está corrigida e o resultado seria idêntico. Fica aqui como registro do que foi feito.
Backup do banco antes da correção: backups/cotas_2026-12-18_antes_correcao_intramensal.json

Problema: nos fechamentos forçados de abr/25–mai/26 (problemas_frequentes.md, item 3) só o último
dia útil de cada mês recebeu a cota oficial. Os dias de dentro do mês ficaram na série antiga,
~12–18% abaixo. Resultado: picos no último dia de cada mês que voltavam no dia seguinte, um salto
falso em jun/26, drawdown de −15,78% e vol errados.

Método: dentro de cada mês, mantém o movimento diário da série antiga e distribui igualmente
(geometricamente) a diferença até o fechamento oficial.

Uso: python corrigir_cotas_intramensal.py backup.json            (só simula)
     python corrigir_cotas_intramensal.py backup.json --gravar   (pede confirmação e grava)
"""
import collections
import json
import sys

from _comum import post, confirmar, QTD_COTAS

ATE = "2026-06"  # corrige os meses anteriores a jun/2026


def nova_serie(rows):
    rows = sorted(rows, key=lambda r: r["data"])
    bym = collections.defaultdict(list)
    for r in rows:
        bym[r["data"][:7]].append(r)
    novo = {r["data"]: float(r["cota"]) for r in rows}
    E_prev = B = None
    for k in sorted(bym):
        L = bym[k]
        if E_prev is None:  # 1º mês (abr/25): só o fechamento
            E_prev = B = float(L[-1]["cota"])
            continue
        if k >= ATE:
            break
        n = len(L)
        E = float(L[-1]["cota"])
        raw = [float(r["cota"]) for r in L[:-1]]
        resid = E / (E_prev * raw[-1] / B)
        for i, r in enumerate(L[:-1]):
            novo[r["data"]] = round(E_prev * (raw[i] / B) * resid ** ((i + 1) / n), 6)
        E_prev, B = E, raw[-1]
    datas = [r["data"] for r in rows]
    out = []
    for i, d in enumerate(datas):
        c = novo[d]
        ret = c / novo[datas[i - 1]] - 1 if i else 0.0
        out.append({"data": d, "cota": c, "retorno_dia": round(ret, 10)})
    return rows, out


if __name__ == "__main__":
    rows, out = nova_serie(json.load(open(sys.argv[1], encoding="utf-8")))
    antigo = {r["data"]: r for r in rows}

    def mudou_cota(o):
        return abs(o["cota"] - float(antigo[o["data"]]["cota"])) > 1e-9

    muda = [o for o in out if mudou_cota(o)
            or abs(o["retorno_dia"] - float(antigo[o["data"]]["retorno_dia"] or 0)) > 1e-7]
    print(f"{len(muda)} linhas a regravar ({sum(map(mudou_cota, out))} com cota nova; o resto só retorno_dia)")
    if "--gravar" in sys.argv and muda and confirmar("Gravar?"):
        for k, o in enumerate(muda, 1):
            pl = antigo[o["data"]]["pl"]
            payload = {"data": o["data"], "cota": o["cota"], "retorno_dia": o["retorno_dia"],
                       "pl": float(pl) if pl and not mudou_cota(o) else round(o["cota"] * QTD_COTAS, 2)}
            r = post("/api/cota-manual", payload)
            if r.status_code != 200:
                print("  ✗", o["data"], r.status_code, r.text[:100])
            if k % 50 == 0:
                print(f"  {k}/{len(muda)}")
        print("Gravado.")
