# Problemas Frequentes e Lições Aprendidas — Prospecta FIM

Tudo o que já deu errado no Hub e no backend, por que deu errado e como resolver. Leia antes de mexer em cota ou preço. Os scripts citados estão em `ferramentas_scripts.md`.

**Regra de ouro:** primeiro diagnostica (`diagnostico.py`, que só lê), depois corrige o **mínimo necessário**, a partir do dia do problema para frente. Nunca "recalcula tudo desde o início" para ver se resolve.

---

## 1. Série de preço misturada (o caso IVV): o pior incidente da história do fundo

**Sintoma:** um ativo aparece com +50%, +69% ou −48% em um dia ou num mês. O acumulado do fundo dá um salto e o painel de atribuição mostra um retorno absurdo.

**Causa:** o banco passou a ter, para o mesmo ativo, preços de **duas séries diferentes**. No caso real (nov/2026), o IVV está em `ATIVOS_USD`, então o backend espera o **IVV americano em dólar** (~US$ 700–790). Em vários momentos foram gravados manualmente preços do **IVVB11**, o ETF brasileiro em reais (~R$ 350–470). Na virada entre uma série e outra, o retorno calculado é a razão entre dois números que não têm relação entre si.

**Como a confusão começou:** os ~780 do IVV no banco pareciam "errados" porque não batiam com o IVVB11. Na verdade **estavam certos**: eram o IVV americano em dólar, que é o que o backend espera. A tentativa de "corrigir" para IVVB11, seguida de uma cascata desde 2025, destruiu o histórico de cotas, que depois teve de ser reconstruído com âncoras (ver item 3).

**Prevenção:**
- **Um ativo tem uma série só, numa moeda só.** Ativo em `ATIVOS_USD` usa sempre o ticker americano em US$. Ativo da B3 usa sempre o preço em R$ do próprio ativo.
- O BOVA11 usa o preço do **ETF BOVA11 em R$**, nunca os pontos do Ibovespa (166.698 pontos ≠ preço do BOVA11).
- Antes de gravar qualquer preço manual, compare com o último preço do banco. Uma diferença acima de ~20% num dia quase sempre indica série errada (`inserir_precos_entrada.py` faz essa checagem).
- Lembre que preço `manual` não é sobrescrito pelo job. Se você gravar à mão o dia D numa série, o job grava D+1 na série do Yahoo e a mistura acontece sozinha.

**Correção:** `conferir_serie_ativo.py` compara o banco com o Yahoo e regrava os dias divergentes. Não mexe em cota. Depois, avalie se a cota dos dias afetados precisa de ajuste (item 3).

---

## 2. Peso errado no rebalance ("o peso explode" / "continua acumulando errado")

**Sintoma:** depois de trocar um ativo, o fundo passa a andar demais ou de menos todo dia, ou o ativo novo não mexe a cota.

**Causas e verificações (todas obrigatórias em todo rebalance):**

| Erro | O que acontece | Como evitar |
|---|---|---|
| Nova entrada de `CARTEIRAS` não soma 1.0 (adicionou o ativo novo, mas não tirou de onde saiu o dinheiro) | Alavancagem ou caixa sem rendimento, que **se acumula todo dia** | Conferir a soma por script antes de entregar. Sempre perguntar ou confirmar de onde sai o funding (ex.: "tira da LFT") |
| Editou a entrada antiga em vez de criar uma nova | O passado muda se algum dia alguém rodar `batimento-historico` | Sempre **acrescentar** uma entrada com a data do rebalance |
| Ativo novo fora do `YAHOO_TICKERS` | Sem preço, o ativo é ignorado em silêncio e o peso dele vira caixa | Adicionar o ticker (com `.SA` se for B3) |
| Ativo em dólar fora de `ATIVOS_USD` | Retorno sem câmbio | Adicionar em `ATIVOS_USD` (agora é um lugar só) |
| Ativo em real dentro de `ATIVOS_USD` | Retorno ganha uma variação cambial falsa | Ex.: CURY3 estava, por engano, como USD em versões antigas |
| Nome diferente entre `CARTEIRAS`, `YAHOO_TICKERS` e o banco (`"BTC"` × `"Bitcoin"`) | Ativo sem preço | Usar exatamente o nome interno (o valor no `YAHOO_TICKERS`) |
| Hub atualizado e backend não (ou o contrário) | O Hub mostra uma carteira e a cota anda com outra | **Sempre entregar os dois arquivos juntos** |
| Classe (`cls`) com nome fora do padrão no Hub | Ativo sem PM, ícone ou correlação no painel de risco | Usar `RF Brasil`, `RF Global`, `Ações BR`, `Ações Globais`, `Commodities` ou `Cripto` |

---

## 3. Cascata que destrói o histórico

**Sintoma:** depois de "recalcular a cascata" para corrigir um dia, meses antigos mudaram. Já aconteceu de a cota ficar abaixo de 1,0 e de 8 meses aparecerem com retorno zero.

**Causa:** `POST /api/batimento-historico` recalcula o dia **do zero**, com os preços do banco e a carteira vigente. Ele **apaga**:
- P&L de derivativo lançado naquele dia
- Cotas forçadas (âncoras) e ajustes de gestão
- Qualquer correção feita via `/api/cota-manual`

Além disso, o histórico de abr/2025 a mai/2026 tem dias sem preço de alguns ativos e preços que não reproduzem os retornos oficiais. Recalcular esse período gera números que nunca existiram.

**Estado oficial do histórico (não recalcular):**
- **abr/25–mai/26:** fechamentos mensais forçados com os retornos oficiais da planilha do fundo: abr/25 +0,3%, mai +1,1%, jun +0,6%, jul +1,4%, ago +0,5%, set +0,9%, out +8,0%, nov +1,5%, dez +1,1%, jan/26 +3,8%, fev +0,6%, mar −4,1%, abr +1,9%, mai +0,4%.
- **09/09/2026:** âncora de cota 1,160070 (foto do Hub, +16,01% acumulado).
- **out/26:** retorno fixado em −1,55% por decisão do gestor.
- **nov/26 (17/11):** o salto artificial do IVV em novembro foi **diluído por decisão do gestor** igualmente entre os meses de abr/25 a out/26 (mesmo fator multiplicativo por mês). O acumulado foi preservado em ~+19,67% e novembro ficou com o retorno real. Todas as cotas diárias até essa data foram regravadas via `cota-manual`.
- **18/12/2026 (correção das cotas de dentro do mês):** nos fechamentos forçados de abr/25–mai/26 só o último dia útil de cada mês tinha recebido a cota oficial; os outros dias tinham ficado na série antiga, ~12–18% abaixo. No gráfico do Hub isso aparecia como um fundo sempre abaixo do CDI, com picos no fim de cada mês e um salto falso em jun/26; o drawdown aparecia como −15,78% e a vol estava errada. Com aprovação do gestor, as 257 cotas de dentro do mês foram regravadas (mantendo o movimento diário e chegando exatamente no fechamento oficial) e o `retorno_dia` de toda a série foi recalculado (421 linhas). Fechamentos mensais, retornos mensais e acumulado **não mudaram**; o drawdown passou a −6,62% e a vol a 6,19%. Script: `scripts/corrigir_cotas_intramensal.py`. Backup do banco antes da correção: `backups/cotas_2026-12-18_antes_correcao_intramensal.json`.

**Regra:** `cascata.py` tem uma `ANCORA_MINIMA` (hoje **2026-11-18**). Não recalcule antes dela. Para um P&L de derivativo, **não use cascata**: use `lancar_pl_derivativo.py`, que reescala os dias seguintes multiplicando pelo mesmo fator e preserva os ajustes.

---

## 4. `retorno_dia` vazio ou inconsistente

**Sintoma:** a vol anualizada, o VaR, o "% de dias positivos" ou o gráfico de retornos diários ficam estranhos, mesmo com as cotas certas.

**Causa:** os scripts de correção gravaram cotas via `/api/cota-manual` sem enviar `retorno_dia`, que ficou NULL. O endpoint também transformava retorno 0 em NULL (corrigido no `main.py` de 01/12/2026). O `/api/metricas` calcula a vol só com os dias que têm `retorno_dia`.

**Correção:** `recalcular_retorno_dia.py` regrava `retorno_dia = cota/cota_anterior − 1` sem mudar nenhuma cota. **Pendente:** rodar uma vez depois do deploy do `main.py` novo, porque a diluição de novembro deixou quase todo o histórico sem `retorno_dia`.

---

## 5. Cota em feriado

**Causa:** o scheduler roda às 18h todo dia útil da semana e **não conhece feriados**. Em feriado nacional (02/11, 20/11, 25/12, Carnaval etc.) ele cria uma cota com o movimento só dos ativos de fora.

**Correção:** `DELETE /api/cota/YYYY-MM-DD`. O `diagnostico.py` lista as cotas em feriado (a lista está em `_comum.py`, conferir com o calendário B3 todo ano).

**Regra de P&L:** se um trade encerrar em feriado, o P&L vai no **último dia útil anterior**. Exemplo: o DI Steepener encerrou em 02/11/2026 (Finados) e o P&L entrou em outubro.

---

## 6. Hub mostra um acumulado e o banco outro

**Exemplos:** Hub com 13,21% e banco com 13,55%. Gráfico mensal desatualizado.

**Causa:** os KPIs vêm da API, mas as barras mensais, a curva acumulada e o drawdown vêm de `MONTHLY_FUND`/`MONTHLY_CDI`/`MONTHLY_LABELS`, que são fixos no HTML.

**Correção:** no fechamento de todo mês, rodar `gerar_arrays_hub.py` e colar as linhas no Hub, junto com `MESES_DISPONIVEIS`/`MESES_LABELS`. O primeiro mês é abr/25 (+0,30%), e o gráfico começa em "mar/25" = 0%.

**Outro motivo:** o gestor abriu um HTML antigo. O Hub é um arquivo, então confira se a versão publicada no GitHub é a última.

---

## 7. Atribuição mostra ativo com retorno absurdo, mas a cota está certa

O `/api/atribuicao` calcula a contribuição de cada ativo com os **preços** do banco, não com as cotas. Se a cota foi ajustada à mão, mas o preço continua com a série misturada, a atribuição continua errada. Corrija o preço (item 1) sem mexer na cota.

---

## 8. Erros de dados externos

- **yfinance devolve MultiIndex:** nas versões novas, `df["Close"]` é um DataFrame. Use `raw = df["Close"]; if hasattr(raw, "columns"): raw = raw.iloc[:, 0]`. Sem isso aparece `TypeError: unsupported format string passed to Series.__format__`.
- **API do Tesouro Direto:** falha em silêncio no Railway e foi abandonada. O PU oficial vem da planilha do Tesouro Transparente (`PrecoTaxaTesouroDireto.csv`, sai com um dia útil de atraso); se ela cair, o batimento segue com o provisório pela Selic e a Saúde dos dados acusa a divergência.
- **NTN-B 2029:** o Tesouro Direto não tem NTN-B 2029 com cupom. A série do banco segue o Tesouro IPCA+ 2029. Entre jun e out/2026 ela esteve uns 18% acima (outra fonte) e voltou para o IPCA+ 2029 em 08/11/2026 (queda de 13,55% no preço, que não entrou na cota porque é antes da âncora).
- **ANBIMA:** o sandbox dá 403, e o acesso de produção depende de aprovação manual. Não está em uso.
- **Timeout do Railway em loops longos:** use retry com espera crescente (o `post()` de `_comum.py` já faz isso).

---

## 9. O Claude não consegue acessar o backend

Isso é normal: o proxy do sandbox bloqueia o Railway (403). O Claude **não deve** tentar outras rotas de rede. Ele escreve um script, o gestor roda e cola o output. Os scripts devem sempre:
1. Mostrar o estado **antes**.
2. Pedir confirmação (`s/n`) antes de gravar.
3. Mostrar o estado **depois**.

---

## 10. Checklist rápido de consulta ao banco

```
GET /api/cota/hoje              → última cota
GET /api/cotas?limit=10         → últimas cotas (ordem decrescente)
GET /api/metricas               → mensal, vol, drawdown
GET /api/carteira               → carteira vigente no backend
GET /api/pesos-reais            → drift contra a meta
GET /api/precos/IVV?limit=10    → série de um ativo (conferir moeda!)
GET /api/atribuicao?mes=2026-11 → contribuição por ativo
```
