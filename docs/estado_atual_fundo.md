# Atualização de 16/12/2026 (gestor: Bruno Clini)

- **Migração da infraestrutura.** Ninguém tinha acesso à conta `prospectafim` (GitHub e Railway). Os repositórios foram
  copiados para `nucleo-de-financas/prospecta-backend` e `nucleo-de-financas/prospecta-hub`, e o backend passou a rodar no
  Railway do Núcleo (API `https://web-production-9a18564a.up.railway.app`), com o banco copiado e conferido linha a linha.
  Hub novo: `https://nucleo-de-financas.github.io/prospecta-hub/`. O `main.py` e o Hub de 01/12 (pendência 1) estão publicados.
- **IBOVL210/220 Bull Spread:** venceu em dez/2026 fora do dinheiro (IBOV perto de 161 mil pontos, strikes de 210 e 220 mil).
  Perda estimada de R$ 41.900 (≈ −0,35% do PL). **Por decisão do gestor, o P&L não foi lançado na cota.** O retorno oficial do
  fundo, portanto, não reflete essa perda.
- O Railway antigo (conta `prospectafim`) será cancelado por quem paga. O plano Hobby precisa ser assinado na conta do Núcleo
  antes do fim do teste de 30 dias.

---

# Estado Atual do Prospecta FIM — passagem de bastão (01/12/2026)

Fotografia do fundo no momento em que Davi Ferrari passa a gestão para Bruno Clini. **Atualize este arquivo a cada rebalance, derivativo aberto ou encerrado e fechamento de mês.** É o primeiro lugar onde o Claude deve olhar para saber "onde estamos".

---

## Equipe

- **Gestor (a partir de dez/2026):** Bruno Clini, ex-Head de Equities
- **Gestor até nov/2026:** Davi Ferrari, Diretor de Asset Management, que construiu o Hub e o backend
- **PMs por área (em `AREA_PM` no Hub):** Renda Fixa: Ishimura · Equities: Bruno (atualizar com o novo head) · Commodities & FX: Henrique

---

## Carteira vigente (desde 27/11/2026)

| Ativo | Peso | Classe (Hub) | Moeda no banco | Observação |
|---|---|---|---|---|
| LFT 2031 | 33,0% | RF Brasil | R$ (PU oficial*) | Funding dos rebalances recentes |
| NTN-B 2029 | 19,5% | RF Brasil | R$ (PU oficial*) | Série do Tesouro IPCA+ 2029 (sem cupom) |
| NTN-B 2035 | 14,5% | RF Brasil | R$ (PU oficial*) | Cupom em 15/05 e 15/11 somado ao retorno |
| IVV | 7,5% | Ações Globais | **US$ (IVV americano)** | Nunca usar IVVB11 |
| BOVA11 | 7,0% | Ações BR | R$ | Entrada em 27/11/2026 com o IBOV a 166.698,56 pts |
| AVGO | 3,0% | Ações Globais | US$ | Entrada em 03/11/2026 |
| TTWO | 3,0% | Ações Globais | US$ | Entrada em 19/11/2026 a US$ 212,64 |
| STIP | 3,0% | RF Global | US$ | |
| IAU | 3,0% | Commodities | US$ | |
| CPER | 2,5% | Commodities | US$ | |
| CANE | 2,0% | Commodities | US$ | |
| REMX | 2,0% | Ações Globais | US$ | |
| **Total** | **100%** | | | |

\* Marcação a mercado pelo PU Base Manhã do Tesouro Transparente. Às 18h o PU do dia ainda não saiu, então o batimento usa um provisório (PU anterior × Selic do dia); a conciliação das 10h e das 17h40 do dia seguinte troca pelo oficial e corrige a última cota. Até dez/2026 as NTN-Bs andavam pela Selic com marcações semanais.

---

## Derivativos abertos

Os de câmbio (hoje só o USD/BRL; EUR/BRL e MXN/CAD foram encerrados em 22/12/2026) entram na cota todo dia desde dez/2026 (`DERIVATIVOS_FX`; o resultado acumulado até 18/11/2026 foi somado na cota de 18/11). Os demais: P&L só no encerramento.


| Posição | Entrada | Estrutura | Plano |
|---|---|---|---|
| USD/BRL Long | 16/09/2026, ampliado em 26/10 a 5,4100 | Nocional 20% | Hedge pós-eleição (vitória de Lula) |
| 5s10s IRS Steepener (USD) | 16/09/2026 | Recebe fixo 5Y USD 9,5M a 4,79% / paga fixo 10Y USD 5M a 4,94–4,97%; DV01 ≈ USD 4.250/bp; margem 12,6% | Spread 15 → 35 bps, stop em 5 bps, prazo de 6 meses |
| IBOVL210/220 Bull Spread | 02/10/2026 | Compra 2.000 IBOVL210 a 3.830 / vende 2.000 IBOVL220 a 1.735; custo líquido R$ 41.900 (0,36% do PL); ganho máximo R$ 158.100 (1,35% do PL); break-even no IBOV 212.095 | **Vence em dez/26: lançar o P&L no vencimento** |

## Encerrados recentes

- **Long SONIA 3M U27 (SO3U27, ICE):** de 10/11 a 22/12/2026. Comprou 30 contratos a 95,190 e saiu a 95,430 (ajuste da ICE em 22/12; o último negócio foi 95,410). Ganho de +24 bps × £750 = £18.000 × GBP/BRL 7,241 = **+R$ 130.338 (+1,08% do PL)**, lançado na cota de 22/12 (1,211566 → 1,224600). Backup em `backups/cotas_2026-12-22_antes_encerrar_sonia.json`. Preço da ICE: `https://www.ice.com/marketdata/api/productguide/charting/contract-data?productId=20484&hubId=23565` (lista dos contratos com o último preço) e `.../charting/data/historical?marketId=<id>&historicalSpan=1` (histórico diário).
- **EUR/BRL vendido:** encerrado em 22/12/2026 a 6,0538 (fechamento do dia). Os 4% restantes renderam **+R$ 17.040 (+0,14% do PL)**, já na cota pela marcação diária; somando a realização parcial de 06/10 (+0,19%), a tese fez +0,33%.
- **MXN/CAD comprado:** encerrado em 22/12/2026 a 0,07138 (fechamento do dia): **−R$ 25.120 (−0,21% do PL)**, já na cota pela marcação diária.
- **DI Steepener jan28/jan31:** de 26/10 a 02/11/2026. Vendeu 123 DI1F28 a 14,875% e comprou 55 DI1F31 a 15,220%; saiu a 14,465% / 15,195%. Spread de 34,5 → 73,0 bps (+38,5 bps), P&L de **+R$ 103.373,90 (+0,90% do PL)**, lançado em outubro (02/11 é feriado).
- **Bitcoin:** encerrado em 27/11/2026, quando o 1% foi para o BOVA11.
- **Ações BR (BOVA11, UTLL11, RAIL3, CURY3, ITUB4, SMAL11, RENT3):** zeradas em 26/10/2026, depois da eleição.
- **USD/JPY vendido (JAPQ26):** tático, fechado perto de zero.

---

## Linha do tempo das carteiras (resumo de `CARTEIRAS`)

- **30/04/2025:** início com LFT, NTN-B 2029, IAU e IVV
- **29/08/2025:** concentração em LTN 2032 + IVV + IAU
- **30/09 e 31/10/2025:** entram BOVA11, URNM, REMX, Bitcoin e CPER
- **20/03/2026:** diversificação com NTN-B 2040, LFT, STIP e RAIL3
- **24/04/2026:** entram Swedish Gov Bond, Siemens Bond, UTLL11, CORN e CANE
- **29/05/2026:** nova base de RF (LFT 2031, NTN-B 2029 e NTN-B 2035)
- **06/08/2026:** saem os bonds europeus, entra CURY3
- **set/2026:** realização de milho (CORN) e urânio (URNM), corte de UTLL11 e aumento de BOVA11. Hedge eleitoral em USD/BRL.
- **07–09/10/2026:** entram ITUB4, SMAL11 e RENT3 (tese de vitória de Flávio Bolsonaro no 2º turno de 25/10)
- **26/10/2026:** zeragem de ações BR depois da vitória de Lula; tudo para LFT 2031 (48,5%); USD/BRL vai a 20%
- **03/11/2026:** IVV 7,5% e AVGO 3% (LFT de 48,5% para 42%)
- **19/11/2026:** TTWO 3% (LFT de 42% para 39%)
- **27/11/2026:** BOVA11 7%; Bitcoin zerado; LFT de 39% para 33%

---

## Performance (referência)

- Retornos oficiais de abr/25 a mai/26 (planilha do fundo): +0,3 · +1,1 · +0,6 · +1,4 · +0,5 · +0,9 · **+8,0** · +1,5 · +1,1 · **+3,8** · +0,6 · **−4,1** · +1,9 · +0,4 (%)
- 09/09/2026: cota 1,160070 (+16,01%)
- Out/2026: −1,55% (decisão do gestor, choque pós-eleição)
- Meados de nov/2026: acumulado de ~+19,7% depois da diluição do salto do IVV (ver `problemas_frequentes.md`, item 3). Nessa diluição, cada mês de abr/25 a out/26 foi multiplicado pelo mesmo fator (estimado em cerca de +0,25 p.p. por mês, sem conferência no banco). Por isso os retornos mensais no banco ficam um pouco acima dos valores listados.
- 18/12/2026: cotas de dentro do mês de abr/25–mai/26 corrigidas (fechamentos iguais). Retornos mensais no banco: abr/25 +0,51 · +1,31 · +0,81 · +1,61 · +0,71 · +1,11 · **+8,23** · +1,71 · +1,31 · **+4,02** · +0,81 · **−3,90** · +2,11 · +0,61 · jun/26 −3,58 · −0,89 · +2,05 · −0,08 · out/26 −1,34 · nov/26 +0,96 (%). Acumulado em 17/12/2026: +18,77% (cota 1,193724, base 1,005103 do primeiro registro; +19,37% sobre a cota 1,0). Máx. drawdown −6,62%, vol 6,19%.
- 22/12/2026: cotas de 19/11 a 21/12/2026 corrigidas com o PU oficial dos Tesouros (as NTN-Bs andavam pela Selic com marcação semanal, e o cupom da NTN-B 2035 de 16/11 tinha entrado como perda). Script `scripts/corrigir_cotas_tesouros.py` (já rodado; backup em `backups/cotas_2026-12-22_antes_correcao_tesouros.json`). nov/26 passou de +0,96% para **+1,31%**; dez/26 até 21/12 de +0,56% para +0,66%. Cota em 21/12/2026: 1,202460 (antes 1,197099, +0,45%). Acumulado +19,64% sobre o primeiro registro (+20,25% sobre a cota 1,0). Máx. drawdown −6,62%, vol 6,18%.
- 22/12/2026 (tarde): derivativos de câmbio passam a entrar na cota todo dia (`DERIVATIVOS_FX`). Script `scripts/corrigir_cotas_cambio.py` (já rodado; backup em `backups/cotas_2026-12-22_antes_correcao_cambio.json`): +1,64% em 18/11 (resultado acumulado desde a entrada de cada posição) e o câmbio de cada dia desde 19/11. nov/26 **+1,99%**, dez/26 até 21/12 **+0,83%**. Cota em 21/12/2026: 1,212576. Acumulado +20,64% sobre o primeiro registro. Máx. drawdown −6,62%, vol 6,36%. Resultado das posições de câmbio até 21/12: +R$ 104 mil (+0,86% do PL).
- 22/12/2026: apagadas as 19 cotas gravadas em fim de semana ou feriado (jun–nov/2026, inclusive o domingo 25/10 e o feriado 20/11). As outras cotas e todos os fechamentos de mês não mudaram; o retorno do dia útil seguinte absorveu o do dia apagado. Script `scripts/remover_cotas_dias_sem_pregao.py` (backup em `backups/cotas_2026-12-22_antes_remover_dias_sem_pregao.json`). Vol 6,36% → 6,13%; máx. drawdown −6,62% → **−6,18%** (pico em 09/10/2026). Conferido depois: o −4,48% de 26/10/2026 (antes gravado no domingo 25/10) **é real**, a queda pós-eleição (a carteira de 23/10 caiu ≈ −5,35% até 26/10, com as ações BR de −14% a −40% e as NTN-Bs de −3% a −7%). O drawdown de ~−6,2% é, portanto, real. Outubro com o PU oficial dos Tesouros só mudaria o caminho do mês (01/10 +1,93% → +0,14%), sem efeito relevante nos indicadores; por decisão do gestor, ficou como está. Continua sem explicação o −2,64% de 01/06/2026.
- **Fonte da verdade para números atuais: o banco** (`/api/metricas`, `diagnostico.py`), não este arquivo.

---

## Pendências na passagem (em ordem)

1. **Subir no GitHub o `main.py` e o Hub de 01/12/2026** (pacote de passagem). Eles trazem BOVA11/Bitcoin/LFT de 27/11, a lista única `ATIVOS_USD`, o `/api/pesos-reais` funcionando, a correção do `cota-manual` e as correções do Hub (classe do BOVA11, meses da atribuição, lixo no fim do arquivo).
2. Rodar `recalcular_retorno_dia.py` uma vez (`retorno_dia` vazio no histórico).
3. **Fechar novembro/2026:** cadastrar o CDI de jun–nov/26 no banco, rodar `gerar_arrays_hub.py` e atualizar os arrays do Hub. Os arrays atuais estão desatualizados desde 03/11 e não refletem a diluição.
4. Conferir a série do IVV de nov/26 (`conferir_serie_ativo.py`): tudo em US$ e sem valores ~R$ 450 de IVVB11.
5. Conferir se existe cota em 20/11/2026 (feriado) e apagar se houver.
6. Lançar o P&L do IBOV Bull Spread no vencimento de dez/26.
7. Criar o calendário macro de 2027 no Hub (`EVENTS_2026` / `FUND_EVENTS`).
8. Atualizar o `AREA_PM` com a nova estrutura de PMs.
9. Desejável: persistir atas, teses, trainees e pendências no backend; marcar NTN-B a mercado; mover chaves para variáveis de ambiente; montar a lâmina no padrão Impactus.
