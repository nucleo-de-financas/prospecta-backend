"""
Correção de 22/12/2026 (aprovada pelo gestor): troca, de 19/11 a 18/12/2026, a parte do retorno
diário que vinha dos Tesouros (PU pela Selic + marcação semanal) pela do PU oficial do Tesouro
Transparente. O resto do retorno de cada dia é preservado (retorno implícito da cota gravada).
Os dias seguintes só acompanham o novo nível.

Entrada: backups/ajuste_tesouros_2026-11-19_a_2026-12-18.json (ajuste por dia, já calculado).
Backup antes da correção: backups/cotas_2026-12-22_antes_correcao_tesouros.json

JÁ FOI RODADO. Não rode de novo: aplicaria o ajuste duas vezes.
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from _comum import get, post

RAIZ = Path(__file__).resolve().parent.parent
ANCORA = "2026-11-18"


def main(gravar=False):
    ajuste = json.load(open(RAIZ / "backups/ajuste_tesouros_2026-11-19_a_2026-12-18.json"))["ajuste_retorno"]
    cotas = sorted(get("/api/cotas?limit=2000"), key=lambda r: r["data"])
    i0 = next(i for i, r in enumerate(cotas) if r["data"] == ANCORA)
    nova_ant = cotas[i0]["cota"]
    saida = []
    for i in range(i0 + 1, len(cotas)):
        r, ant = cotas[i], cotas[i - 1]
        ret = r["cota"] / ant["cota"] - 1 + ajuste.get(r["data"], 0.0)
        nova = round(nova_ant * (1 + ret), 6)
        saida.append({"data": r["data"], "cota": nova, "retorno_dia": round(nova / nova_ant - 1, 8),
                      "pl": round(nova * 10_000_000, 2), "antes": r["cota"]})
        nova_ant = nova
    for s in saida:
        print(s["data"], s["antes"], "->", s["cota"])
    if gravar:
        for s in saida:
            post("/api/cota-manual", {k: s[k] for k in ("data", "cota", "retorno_dia", "pl")})
        print("gravado:", len(saida))
    return saida


if __name__ == "__main__":
    main(gravar="--gravar" in sys.argv)
