# Ferramentas — scripts operacionais do Prospecta FIM

O Claude **não acessa o Railway**: o proxy do sandbox bloqueia o host. Por isso, toda leitura ou correção do banco é feita com estes scripts, rodados no PC do gestor (Spyder, VS Code ou terminal).

**Como usar:** coloque todos os `.py` numa pasta só, edite as constantes em MAIÚSCULAS no topo do script, rode e cole o output na conversa. Os scripts que gravam sempre mostram o estado antes, pedem confirmação `s/n` e mostram o resultado depois.

**Dependências:** `pip install requests yfinance pandas`

**Quando o Claude escrever um script novo,** ele segue o mesmo padrão: importa `_comum.py`, faz dry-run, pede confirmação e nunca recalcula antes da âncora.

| Script | Para que serve |
|---|---|
| `_comum.py` | Funções compartilhadas: URL da API, GET/POST com retry, leitura de cotas, fechamentos mensais e lista de feriados. **Precisa estar na mesma pasta dos outros scripts.** |
| `diagnostico.py` | **Só lê.** Mostra os fechamentos mensais, os últimos 15 dias, as cotas em feriado, os saltos acima de 2%, o `retorno_dia` inconsistente e a carteira vigente com os últimos preços (sinaliza série misturada). Rodar antes de qualquer correção e colar o output para o Claude. |
| `inserir_precos_entrada.py` | Grava o preço de entrada de ativos novos num rebalance e compara com o último preço do banco, alertando quando a série ou a moeda parecem erradas. |
| `lancar_pl_derivativo.py` | Lança o P&L realizado de um derivativo: ajusta a cota do dia e **reescala os dias seguintes** pelo mesmo fator, sem cascata. |
| `cascata.py` | Recalcula os dias a partir de uma data via `batimento-historico`. Tem trava de `ANCORA_MINIMA`. Usar só quando os **preços** de um dia recente foram corrigidos. |
| `conferir_serie_ativo.py` | Compara a série de um ativo no banco com o Yahoo e, se você confirmar, regrava os dias divergentes. Não mexe em cota. |
| `recalcular_retorno_dia.py` | Regrava `retorno_dia = cota/cota_anterior − 1` onde estiver vazio ou inconsistente. Não muda nenhuma cota. |
| `corrigir_cotas_intramensal.py` | **Já rodado em 18/12/2026; não rodar de novo.** Registro da correção das cotas de dentro do mês de abr/25–mai/26 (ver `problemas_frequentes.md`, item 3). |
| `corrigir_cotas_tesouros.py` | **Já rodado em 22/12/2026; não rodar de novo** (aplicaria o ajuste duas vezes). Registro da correção das cotas de 19/11 a 21/12/2026 com o PU oficial dos Tesouros. Ajustes por dia em `backups/ajuste_tesouros_2026-11-19_a_2026-12-18.json`. |
| `corrigir_cotas_cambio.py` | **Rodado uma vez na ativação do câmbio diário; não rodar de novo.** Soma às cotas de 18/11/2026 em diante o resultado dos derivativos de câmbio e carrega os preços de EURBRL, MXNCAD, CADBRL e IRX. |
| `remover_cotas_dias_sem_pregao.py` | **Rodado em 22/12/2026.** Apaga cotas em fim de semana ou feriado e acerta o retorno do dia útil seguinte (as cotas não mudam). |
| `gerar_arrays_hub.py` | Gera `MONTHLY_FUND`, `MONTHLY_CDI`, `MONTHLY_LABELS`, `MESES_DISPONIVEIS` e `MESES_LABELS` para colar no Hub no fechamento do mês. Também avisa sobre CDI faltando. |

### Qual usar
- Cota de hoje estranha → `diagnostico.py`, depois corrigir o preço (`conferir_serie_ativo.py` ou `/api/preco-manual`), depois `cascata.py` a partir do dia.
- Rebalance → `main.py` e Hub novos, depois `inserir_precos_entrada.py`.
- Derivativo encerrado → `lancar_pl_derivativo.py`.
- Fechamento do mês → `diagnostico.py`, `PUT /api/cdi` e `gerar_arrays_hub.py`.
- Vol, VaR ou gráfico diário estranhos → `recalcular_retorno_dia.py`.

---

## _comum.py

```python
"""
_comum.py — funções compartilhadas pelos scripts operacionais do Prospecta FIM.
Coloque este arquivo na mesma pasta dos outros scripts.
Rodar no Spyder/PC (o sandbox do Claude não acessa o Railway).
"""
import time
from collections import defaultdict
from datetime import date

import requests

BASE_URL = "https://web-production-9a18564a.up.railway.app"
QTD_COTAS = 10_000_000  # PL = cota × 10M

# Feriados nacionais (B3 fechada). Conferir o calendário B3 a cada ano.
FERIADOS = {
    # 2025
    "2025-01-01","2025-03-03","2025-03-04","2025-04-18","2025-04-21","2025-05-01",
    "2025-06-19","2025-11-20","2025-12-24","2025-12-25","2025-12-31",
    # 2026
    "2026-01-01","2026-02-16","2026-02-17","2026-04-03","2026-04-21","2026-05-01",
    "2026-06-04","2026-09-07","2026-10-12","2026-11-02","2026-11-20","2026-12-24",
    "2026-12-25","2026-12-31",
    # 2027
    "2027-01-01","2027-02-08","2027-02-09","2027-03-26","2027-04-21","2027-05-27",
    "2027-09-07","2027-10-12","2027-11-02","2027-11-15","2027-12-24","2027-12-31",
}


def get(path, timeout=40):
    r = requests.get(BASE_URL + path, timeout=timeout)
    r.raise_for_status()
    return r.json()


def post(path, payload, tentativas=4, timeout=60):
    for i in range(tentativas):
        try:
            return requests.post(BASE_URL + path, json=payload, timeout=timeout)
        except Exception:
            if i == tentativas - 1:
                raise
            time.sleep(3 * (i + 1))


def cotas():
    """Todas as cotas, em ordem crescente de data."""
    return sorted(get("/api/cotas?limit=5000"), key=lambda x: x["data"])


def fechamentos_mensais(lista=None):
    """{'YYYY-MM': (data_ultimo_dia, cota)}"""
    lista = lista or cotas()
    por_mes = defaultdict(list)
    for c in lista:
        por_mes[c["data"][:7]].append(c)
    return {m: (v[-1]["data"], float(v[-1]["cota"])) for m, v in sorted(por_mes.items())}


def confirmar(msg):
    return input(f"{msg} (s/n): ").strip().lower() == "s"


def eh_dia_util(d: str) -> bool:
    return date.fromisoformat(d).weekday() < 5 and d not in FERIADOS
```

## diagnostico.py

```python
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
```

## inserir_precos_entrada.py

```python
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
```

## lancar_pl_derivativo.py

```python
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
```

## cascata.py

```python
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
```

## conferir_serie_ativo.py

```python
"""
conferir_serie_ativo.py — compara a série de preços de UM ativo no banco
com o Yahoo Finance e (opcional) corrige os dias divergentes.
Não mexe em cotas. Depois de corrigir preços, decida se precisa de cascata.

Foi assim que se resolveu o caso do IVV (banco misturando IVV em US$ com IVVB11 em R$).
"""
from datetime import date, timedelta
import yfinance as yf
from _comum import get, post, confirmar

ATIVO   = "IVV"          # nome interno no banco
TICKER  = "IVV"          # ticker do Yahoo (ver YAHOO_TICKERS no main.py)
DESDE   = "2026-10-01"
TOLER   = 0.03           # 3% de diferença = divergente

df = yf.download(TICKER, start=DESDE, end=str(date.today() + timedelta(days=1)),
                 auto_adjust=False, progress=False)
raw = df["Close"]
if hasattr(raw, "columns"):      # yfinance novo devolve MultiIndex
    raw = raw.iloc[:, 0]
ref = {str(k.date()): float(v) for k, v in raw.dropna().items()}

def ref_em(d):
    dt = date.fromisoformat(d)
    for k in range(7):
        x = str(dt - timedelta(days=k))
        if x in ref:
            return ref[x]

banco = sorted([p for p in get(f"/api/precos/{ATIVO}?limit=2000") if p["data"] >= DESDE], key=lambda x: x["data"])
corrigir = []
for p in banco:
    y = ref_em(p["data"])
    if y is None:
        continue
    diff = p["preco"] / y - 1
    flag = "  ← DIVERGE" if abs(diff) > TOLER else ""
    print(f"  {p['data']}  banco {p['preco']:10.2f} [{p['fonte']:7s}]  yahoo {y:10.2f}  {diff*100:+6.1f}%{flag}")
    if flag:
        corrigir.append((p["data"], y))

print(f"\n{len(corrigir)} dias divergentes")
if corrigir and confirmar("Sobrescrever com o Yahoo?"):
    for d, y in corrigir:
        r = post("/api/preco-manual", {"data": d, "ativo": ATIVO, "preco": round(y, 4), "fonte": "manual"})
        print(f"  {'✓' if r.status_code == 200 else '✗'} {d} {y:.2f}")
```

## recalcular_retorno_dia.py

```python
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
```

## gerar_arrays_hub.py

```python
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
```
