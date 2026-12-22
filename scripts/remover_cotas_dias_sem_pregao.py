"""
Correção de 22/12/2026 (aprovada pelo gestor): apaga as cotas gravadas em fim de semana ou feriado
nacional (calendário ANBIMA). As outras cotas não mudam; o retorno_dia do dia útil seguinte passa a
ser cota / cota do dia útil anterior − 1. Nenhum fechamento de mês muda.

Backup: backups/cotas_2026-12-22_antes_remover_dias_sem_pregao.json
JÁ FOI RODADO. Rodar de novo não faz mal (não acha nada para apagar), mas não é necessário.
"""
import sys, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from _comum import get, post
import requests
from _comum import BASE_URL as API

src = (Path(__file__).resolve().parent.parent / "main.py").read_text()
ns = {"date": dt.date, "timedelta": dt.timedelta}
exec(src[src.index("def _pascoa"):src.index("def ultimo_dia_util")], ns)


def main(gravar=False):
    cot = sorted(get("/api/cotas?limit=2000"), key=lambda r: r["data"])
    tira = {r["data"] for r in cot if not ns["dia_util"](dt.date.fromisoformat(r["data"]))}
    resto = [r for r in cot if r["data"] not in tira]
    ajustes = []
    for k in range(1, len(resto)):
        r, p = resto[k], resto[k - 1]
        if any(p["data"] < t < r["data"] for t in tira):
            ajustes.append({"data": r["data"], "cota": r["cota"], "retorno_dia": r["cota"] / p["cota"] - 1, "pl": r["pl"]})
    print("apagar:", sorted(tira))
    for a in ajustes:
        print("retorno de", a["data"], "->", f"{a['retorno_dia']*100:+.4f}%")
    if gravar:
        for d in sorted(tira):
            print(d, requests.delete(f"{API}/api/cota/{d}", timeout=60).json())
        for a in ajustes:
            post("/api/cota-manual", a)
        print("pronto")


if __name__ == "__main__":
    main(gravar="--gravar" in sys.argv)
