"""
Correção de dez/2026 (aprovada pelo gestor): passa a contar na cota o resultado diário dos
derivativos de câmbio (USD/BRL, EUR/BRL, MXN/CAD), que antes só entrava no encerramento.

1. Carrega os preços de EURBRL, MXNCAD, CADBRL e IRX (backups/precos_cambio_2026.json).
2. 18/11/2026 (âncora): soma o resultado acumulado desde a entrada de cada posição até ali.
3. 19/11 em diante: retorno do dia = retorno gravado + retorno do câmbio do dia.
   Dias sem ajuste no arquivo (já calculados pelo backend novo) só acompanham o novo nível.

Entrada: backups/ajuste_cambio_2026-11-18_a_2026-12-21.json
Backup antes da correção: backups/cotas_<data>_antes_correcao_cambio.json (gerado aqui)

JÁ FOI RODADO depois de gravado. Não rode de novo: aplicaria o ajuste duas vezes.
"""
import json, sys
from datetime import date
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from _comum import get, post

RAIZ = Path(__file__).resolve().parent.parent
ANCORA = "2026-11-18"


def main(gravar=False):
    aj = json.load(open(RAIZ / "backups/ajuste_cambio_2026-11-18_a_2026-12-21.json"))
    cotas = sorted(get("/api/cotas?limit=2000"), key=lambda r: r["data"])
    i0 = next(i for i, r in enumerate(cotas) if r["data"] == ANCORA)
    saida, nova_ant = [], None
    for i in range(i0, len(cotas)):
        r, ant = cotas[i], cotas[i - 1]
        ret = r["cota"] / ant["cota"] - 1
        if r["data"] == ANCORA:
            ret = (1 + ret) * (1 + aj["lump_18_11"]) - 1
            nova = round(ant["cota"] * (1 + ret), 6)
        else:
            ret += aj["ret_fx"].get(r["data"], 0.0)
            nova = round(nova_ant * (1 + ret), 6)
        base = ant["cota"] if nova_ant is None else nova_ant
        saida.append({"data": r["data"], "cota": nova, "retorno_dia": round(nova / base - 1, 8),
                      "pl": round(nova * 10_000_000, 2), "antes": r["cota"]})
        nova_ant = nova
    for s in saida:
        print(s["data"], s["antes"], "->", s["cota"])
    if gravar:
        (RAIZ / f"backups/cotas_{date.today()}_antes_correcao_cambio.json").write_text(json.dumps(cotas))
        precos = json.load(open(RAIZ / "backups/precos_cambio_2026.json"))["precos"]
        for ativo, linhas in precos.items():
            for l in linhas:
                post("/api/carga-precos", {"data": l["data"], "ativo": ativo, "preco": l["preco"], "fonte": "yahoo"})
        for s in saida:
            post("/api/cota-manual", {k: s[k] for k in ("data", "cota", "retorno_dia", "pl")})
        print("gravado:", len(saida))
    return saida


if __name__ == "__main__":
    main(gravar="--gravar" in sys.argv)
