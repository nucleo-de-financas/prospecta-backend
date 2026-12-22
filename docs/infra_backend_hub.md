# Infraestrutura — Backend e Hub do Prospecta FIM

Referência técnica completa para quem (pessoa ou Claude) for mexer no sistema. Atualizado em 01/12/2026, na passagem de Davi Ferrari para Bruno Clini.

---

## 1. Visão geral

O sistema tem duas peças que vivem no GitHub:

| Peça | Arquivo | O que faz | Onde roda |
|---|---|---|---|
| **Backend** | `main.py` (~1.480 linhas, um arquivo só) | Busca preços, calcula a cota todo dia às 18h, guarda tudo no PostgreSQL e expõe uma API REST | Railway (plano Hobby, pago), com deploy automático a cada push no GitHub (~1–2 min) |
| **Hub** | `Prospecta_Hub_XX.html` (~2.960 linhas, HTML + CSS + JS num arquivo só) | Painel de gestão: dashboard, carteira, performance, risco, calendário, carta etc. Lê a API e mostra os dados | **GitHub Pages**: o site é atualizado sozinho a cada commit do HTML no repositório |

- URL da API: `https://web-production-9a18564a.up.railway.app`
- Stack do backend: FastAPI + PostgreSQL (psycopg2) + APScheduler + yfinance + requests
- O Hub não tem build nem framework. É HTML puro com Chart.js 4.4.0 via CDN.
- O login do Hub é fixo no HTML (`LOGIN_USER` / `LOGIN_PASS`, perto da linha 320).
- Cópia de trabalho de todos os arquivos (código, docs e scripts): pasta `Hub` no OneDrive do Núcleo (`Insper Geral › Núcleo de Finanças › 2026.2 Gestão › Hub`). Ao publicar, o arquivo do Hub precisa substituir o HTML que o GitHub Pages serve, mantendo o mesmo nome no repositório.

**Regra de entrega (inegociável):** sempre entregar o `main.py` **completo** e o Hub **completo**. Nada de patch, diff ou "insira na linha X": o gestor copia o arquivo inteiro para o GitHub.

**O Claude não acessa o Railway.** A rede do sandbox do Claude bloqueia o host (erro 403 no proxy). Toda operação no banco é feita por **scripts Python que o gestor roda no próprio PC** (Spyder/VS Code) e cujo output ele cola de volta na conversa. Ver `ferramentas_scripts.md`.

---

## 2. Banco de dados (PostgreSQL no Railway)

```
cotas_diarias   data (UNIQUE), cota NUMERIC(12,6), retorno_dia, pl, created_at
precos_ativos   (data, ativo) UNIQUE, preco, fonte ('yahoo' | 'tesouro' | 'manual')
cdi_mensal      mes 'YYYY-MM' (PK), taxa decimal (0.0107 = 1,07% no mês)
precos_manuais  legado, não usado
pesos_meta      legado, não usado (os pesos vêm de CARTEIRAS no main.py)
```

Pontos importantes:
- A cota tem 6 casas decimais no banco.
- O PL é sempre `cota × 10.000.000`: o fundo começou com R$10M e 10M de cotas, e não há aplicação nem resgate.
- Preço com `fonte='manual'` **nunca é sobrescrito** pelo job das 18h (`ON CONFLICT ... WHERE fonte <> 'manual'`). Isso protege correções, mas também pode criar uma **série misturada**: um dia manual numa moeda e o dia seguinte vindo do Yahoo em outra. Ver `problemas_frequentes.md`, item 1.
- O `cdi_mensal` só foi semeado até 2026-05 (`_seed_cdi`). Os meses seguintes precisam ser cadastrados com `PUT /api/cdi?mes=YYYY-MM&taxa=0.0107`.

---

## 3. Mapa do `main.py`

| Bloco | Onde | Para que serve / quando mexer |
|---|---|---|
| `PL_INICIAL`, `DATA_T0`, `COTA_T0` | topo | Início do fundo: 30/04/2025, cota 1,0 e R$10M. Não mexer. |
| `YAHOO_TICKERS` | ~linha 46 | `ticker_yahoo → nome_interno`. O job baixa o preço de **todos** os tickers daqui, todo dia, mesmo dos que estão fora da carteira. **Ativo novo de bolsa precisa entrar aqui.** Ações BR usam `.SA` (`"BOVA11.SA": "BOVA11"`). O dólar é `"BRL=X": "USDBRL"`. |
| `CARTEIRAS` | ~linha 70 | Lista cronológica de `(date(...), {ativo: peso})`. `get_carteira_vigente(d)` devolve a **última entrada com data ≤ d**. Cada rebalance = **uma nova entrada no fim da lista**, com a carteira inteira e **soma exatamente 1.0**. Nunca editar entradas antigas. |
| `ATIVOS_USD` | logo após `CARTEIRAS` | **Fonte única** dos ativos cujo preço no banco está em dólar. O retorno deles é `(P_hoje × USDBRL_hoje) / (P_ontem × USDBRL_ontem) − 1`. Ativo em R$ (B3, Tesouro) **nunca** entra aqui. Até 01/12/2026 havia três cópias soltas desse set (em `run_batimento`, `batimento_historico` e `get_atribuicao`), e elas já divergiam. Agora as três funções usam esta constante. |
| `FUTUROS` | após `ATIVOS_USD` | Metadados de derivativos (entrada, long/short, nocional, tese). **Não entra no cálculo da cota.** Só é exibido em `/api/carteira`. |
| `fetch_yahoo*` | ~linha 300 | yfinance com fallback para a API v8 do Yahoo. |
| `fetch_anbima_pu` / `fetch_tesouro` | ~linha 520 | Apesar do nome, **não usa a ANBIMA**. Usa o PU oficial do dia (Tesouro Transparente, `td_precos_oficiais`, mapa `TD_TITULOS`) quando já saiu; senão, PU provisório = PU anterior × (1 + Selic over do dia, BCB série 11). Fonte gravada: `tesouro_oficial` ou `tesouro` (provisório). Título público novo precisa entrar em `TD_TITULOS`, na lista do `fetch_anbima_pu` e no set `TESOUROS` de `run_batimento`. PU menor que 1000 ou igual ao anterior é rejeitado. |
| `conciliar_tesouro` | antes do `startup` | Roda às 10h e às 17h40 (e em `POST /api/tesouro/conciliar`). Troca os PUs provisórios pelos oficiais (só da âncora 18/11/2026 para frente) e corrige **apenas a última cota**, ajustando só a parte do retorno que vem dos Tesouros (ajustes manuais são preservados). |
| `cupom_ntnb` / `vna_ntnb` | antes do `startup` | Cupom semestral das NTN-B com juros (`NTNB_COM_CUPOM`, hoje só a 2035): VNA (IPCA, BCB série 433) × (1,06^0,5 − 1), somado ao retorno no dia em que o PU cai. |
| `DERIVATIVOS_FX` / `retorno_cambio` | antes do `startup` | Derivativos de câmbio marcados a mercado: o batimento soma `retorno_cambio` ao retorno dos ativos (variação do câmbio × unidades + carrego). Preços: `USDBRL`, `EURBRL`, `MXNCAD`, `CADBRL` e `IRX` (Yahoo). `GET /api/derivativos-cambio` dá o acumulado por posição. |
| `checar_saude` / `GET /api/saude` | antes do `startup` | Saúde dos dados (roda às 18h45). Feriados em `feriados_br` (calendário ANBIMA). |
| `run_batimento(data)` | ~linha 525 | O batimento diário. Grava os preços do dia e calcula `nova_cota = cota_anterior × (1 + Σ peso × retorno)`. Pula fim de semana e feriado nacional (`feriados_br`). |
| `startup` | ~linha 1290 | APScheduler: `run_batimento` todo dia às 18h (America/Sao_Paulo). |
| `get_pesos_meta` / `calcular_pesos_reais` | antes de `/api/pesos-reais` | Criadas em 01/12/2026: o endpoint chamava essas funções, mas elas não existiam, então ele sempre dava erro 500. O peso real é calculado a partir do último rebalance, deixando cada ativo andar com o próprio preço em R$. |

### Endpoints

| Método | Rota | Uso |
|---|---|---|
| GET | `/api/cotas?limit=N` | Cotas (ordem **decrescente**). Campos: `data`, `cota`, `retorno_dia` (vem como 0 quando é NULL), `pl` |
| GET | `/api/cota/hoje` | Última cota |
| GET | `/api/metricas` | Retorno total, vol anual (usa `retorno_dia`), drawdown, `monthly`, `cdi_monthly`, Sharpe, VaR |
| GET | `/api/carteira` | `{posicoes:[{ativo,peso}], derivativos:[...]}` da carteira vigente hoje |
| GET | `/api/atribuicao?mes=YYYY-MM` | Contribuição por ativo no mês. É calculada com **preços**, não com cotas |
| GET | `/api/pesos-reais` | Peso meta × real × desvio (alerta a partir de 3 p.p.) |
| GET | `/api/precos/{ativo}?limit=N` | Histórico de preços (`data`, `preco`, `fonte`) |
| GET | `/api/cdi` / PUT `/api/cdi?mes=&taxa=` | Lê / grava o CDI mensal |
| GET | `/api/status`, `/ping` | Saúde da API |
| POST | `/api/batimento?data_str=YYYY-MM-DD` | Roda o batimento completo de um dia: **busca preços na internet** e calcula a cota |
| POST | `/api/batimento-historico` `{"data"}` | Recalcula a cota do dia **com os preços que já estão no banco** e a carteira vigente daquele dia. **Apaga qualquer ajuste manual feito naquele dia.** |
| POST | `/api/cota-manual` `{"data","cota","retorno_dia","pl"}` | Grava ou sobrescreve uma cota. **Sempre envie `retorno_dia` e `pl`.** O `retorno_dia` omitido vira NULL. Até 01/12 o zero também virava NULL; isso foi corrigido. |
| POST | `/api/preco-manual` `{"data","ativo","preco","fonte"}` | Grava ou sobrescreve um preço (use `fonte:"manual"`) |
| POST | `/api/carga-historica`, `/api/carga-precos` | Cargas antigas em lote |
| DELETE | `/api/cota/{data}` | Apaga a cota de um dia (ex.: feriado) |
| DELETE | `/api/preco/{ativo}/{data}` | Apaga um preço |

### Como a cota é calculada (o batimento)

1. A carteira vigente na data vem de `CARTEIRAS`.
2. Para cada ativo, o batimento pega o último preço **≤ data** (`ph`) e o último preço **< data** (`pa`). Se faltar algum dos dois, o ativo é **ignorado em silêncio** e passa a funcionar como caixa com retorno zero.
3. O retorno é `ph/pa − 1`. Para ativos de `ATIVOS_USD`, o câmbio entra junto.
4. `retorno_total = Σ peso × retorno`, e `nova_cota = cota_anterior × (1 + retorno_total)`.

Consequências práticas:
- Os novos pesos valem **para o dia inteiro** da data do rebalance, ou seja, para o retorno de fechamento a fechamento daquele dia.
- Se a soma dos pesos não for 1, o fundo fica alavancado (soma maior que 1) ou com caixa sem rendimento (soma menor que 1). O erro se acumula todo dia.
- **Derivativos de câmbio** entram na cota todo dia (`DERIVATIVOS_FX`). **Os outros derivativos não aparecem na cota** até o P&L ser lançado à mão.

---

## 4. Mapa do Hub (HTML)

### Abas (`TITLES`, ~linha 1682)

Dashboard · Carteira · Performance · Comitê Semanal · Teses de Investimento · Carta do Gestor · Simulador de Rebalance · Calendário Macro · Dados Macro · Scorecard · Gestão de Risco · Análise por Período · Trainees · Manual do Membro · FAQ · Preços Manuais

### O que vem da API (atualiza sozinho)
Os KPIs do Dashboard (cota, retorno do mês, acumulado, PL, vol, drawdown), o gráfico diário de cotas, o painel de atribuição (ao clicar numa barra mensal), as colunas Real/Desvio/Sinal da aba Carteira (`/api/pesos-reais`), Sharpe/VaR e a aba Preços Manuais (que faz POST em `/api/preco-manual`). O Hub recarrega a API a cada 5 minutos.

### O que é ESTÁTICO (precisa ser editado à mão no HTML)

| Constante / bloco | Onde (aprox.) | Quando atualizar |
|---|---|---|
| `CARTEIRA` (array JS) | ~1542 | Todo rebalance. Formato: `{a, t, p, k, cls, long, vol_anual, convicao}`. **Soma de `p` = 1.** Precisa espelhar a última entrada de `CARTEIRAS` do `main.py`. |
| `cls` dos ativos | dentro de `CARTEIRA` | Use **exatamente** um destes nomes: `RF Brasil`, `RF Global`, `Ações BR`, `Ações Globais`, `Commodities`, `Cripto`. Com outro nome, o ativo fica sem ícone, sem PM e sem correlação no painel de risco (`CLS_ICON`, `AREA_PM`, `CORR`). |
| Card "Posições ativas" do Dashboard | ~489 | Tabela fixa com os 5 maiores pesos e o texto "+ N ativos". Atualizar os pesos e o N. |
| Título "Carteira atual — mmm/aa · Rebalance: dd/mm/aaaa" | ~511 | Todo rebalance |
| Card "Derivativos ativos" (`deriv-row`) | ~477 | Abrir, encerrar ou ajustar derivativo |
| Tabela de derivativos da aba Carteira (`<tr>`) | ~548 | Idem |
| `DERIV_TESE` | ~1558 | Idem: direção e descrição da tese |
| `MONTHLY_FUND`, `MONTHLY_CDI`, `MONTHLY_LABELS` | ~1566 | **Todo fechamento de mês.** Alimentam o gráfico de barras mensais, o retorno acumulado e o drawdown da aba Performance. Gere com `gerar_arrays_hub.py`. |
| `MESES_LABELS` / `MESES_DISPONIVEIS` | ~2625 / ~2710 | Todo mês: navegação "Anterior/Próximo" da atribuição |
| `FUND_EVENTS`, `EVENTS_2026` | calendário | Eventos e agenda macro (fixos para 2026; **2027 precisa ser criado**) |
| `AREA_PM` | ~2724 | PM responsável por cada classe. Atualizar se a equipe mudar. |
| `FAQS` | ~1629 | Manual e FAQ |

Padrão visual para encerrar um derivativo: `opacity:0.45`, nome com `text-decoration:line-through`, pill "Encerrado" com fundo `#f0f0f0` e resultado com sinal.

### Limitações conhecidas do Hub
- **Atas do comitê, teses, trainees e pendências não são salvas.** Elas usam `window.storage`, uma API que só existe quando o HTML roda como artefato dentro do Claude. No navegador comum a gravação falha em silêncio e tudo se perde ao recarregar. Para persistir de verdade, seria preciso criar tabelas e endpoints no backend.
- O acumulado do KPI vem da API, mas o gráfico de barras e a curva acumulada da aba Performance vêm dos arrays estáticos. Se os arrays não forem atualizados, os dois números divergem.
- Chaves expostas no HTML e no `main.py`: login do Hub, `FMP_KEY` e credenciais da ANBIMA (que nem são usadas). O ideal é mover para variáveis de ambiente, ou pelo menos garantir que o repositório seja privado.
- Validação rápida depois de editar o Hub: extrair o `<script>` principal e rodar `node --check`. Também conferir que não sobrou lixo depois do `</html>` (já aconteceu).

---

## 5. Deploy

1. Editar o `main.py` e/ou o Hub.
2. Substituir o arquivo inteiro no GitHub e fazer o commit.
3. O Railway faz o redeploy sozinho em 1–2 minutos. O Hub é republicado pelo GitHub Pages em poucos minutos (se não mudar, force o recarregamento com Ctrl+F5 por causa do cache).
4. Se a cota do dia já tiver sido batida com a versão antiga, rodar `POST /api/batimento-historico` para o dia.

Antes de entregar o `main.py`, o Claude deve: compilar (`python -m py_compile`), conferir que a nova entrada de `CARTEIRAS` soma 1.0 e conferir que todo ativo novo em USD está em `ATIVOS_USD`. Antes de entregar o Hub: rodar `node --check` no JS e conferir que `CARTEIRA` soma 1.
