# Fluxo Operacional — Prospecta FIM

As rotinas do gestor e o que o Claude entrega em cada uma. Os detalhes técnicos estão em `infra_backend_hub.md`, os problemas em `problemas_frequentes.md` e os scripts em `ferramentas_scripts.md`.

---

## Convenções do fundo

- Fundo fictício acadêmico do **Núcleo de Finanças do Insper**, área de Asset Management. Multimercado, com benchmark **CDI**.
- Início em **30/04/2025**, com cota 1,0 e PL de R$ 10 milhões (10M de cotas). PL = cota × 10M. Não há aplicações nem resgates.
- Retorno do mês = cota do último dia útil do mês ÷ cota do último dia útil do mês anterior − 1.
- Feriado nacional **não tem cota**.
- O P&L de derivativo entra na cota no dia do encerramento ou da realização parcial. Se cair em feriado, vai no dia útil anterior.
- A banda de drift é de **3 p.p.** Abaixo disso, a posição corre. Acima, o tema vai para o comitê (aba Carteira, coluna Sinal).

---

## 1. Rotina diária

O batimento das 18h roda sozinho. O gestor só confere:
- A cota do dia apareceu no Dashboard e o retorno faz sentido para o dia de mercado.
- Se não apareceu ou está estranha: rodar `diagnostico.py`, colar o output no Claude e seguir `problemas_frequentes.md`.
- Em feriado: apagar a cota criada (`DELETE /api/cota/AAAA-MM-DD`).

---

## 2. Entrada, saída ou troca de ativo (rebalance)

**O pedido típico do gestor** vem curto: "quero entrar em Take Two com 3% a US$ 212,64, tira da LFT", ou "entra no Ibovespa nesse preço com 7%, tira 1% do Bitcoin (encerrando) e o resto da LFT".

**O Claude SEMPRE devolve, na mesma resposta:**
1. **O Hub completo atualizado (HTML):**
   - array `CARTEIRA`, com o ativo novo (`t`, `k` Bloomberg, `cls` válido, `vol_anual`, `convicao`) e os pesos novos. A soma tem de dar 1.
   - card "Posições ativas" do Dashboard (5 maiores pesos + "+ N ativos")
   - título da aba Carteira (mês e data do rebalance)
   - se envolver derivativo: card "Derivativos ativos", tabela da aba Carteira e `DERIV_TESE`
2. **O `main.py` completo atualizado:**
   - nova entrada no fim de `CARTEIRAS` com a data do rebalance, a carteira inteira, soma 1.0 e um comentário (`# Entrada em X (p%) @ preço — saída de Y`)
   - ticker novo em `YAHOO_TICKERS`, se necessário (`.SA` para B3)
   - ativo novo em `ATIVOS_USD`, se for cotado em dólar
3. **O passo a passo pós-deploy**, com o comando ou script pronto:
   - gravar o preço de entrada na data (`inserir_precos_entrada.py`), checando a série e a moeda
   - se a cota do dia já tiver sido batida antes do deploy: `POST /api/batimento-historico` do dia
4. **Uma checagem automática feita pelo Claude:** `py_compile` no `main.py`, soma dos pesos nos dois arquivos e `node --check` no JS do Hub.

**Decisões que o Claude deve confirmar (perguntar só se não estiver claro):** de onde sai o funding, o preço e a moeda de entrada (ex.: pontos do Ibovespa ≠ preço do BOVA11) e a data efetiva.

---

## 3. Derivativos

**Câmbio (desde dez/2026): marcado a mercado todo dia.** As posições de câmbio ficam em `DERIVATIVOS_FX` no `main.py`, e o batimento soma o resultado delas ao retorno do dia:
`P&L do dia = ± unidades × (câmbio hoje − câmbio ontem) × conversão para R$ + carrego`, com `unidades` = nocional em moeda estrangeira, fixo desde a entrada (% do PL na entrada ÷ preço de entrada), e carrego = juro da moeda comprada − juro da moeda vendida por dia útil (CDI do BCB; T-bill 3m `^IRX` para o dólar; taxas fixas para euro, peso mexicano e dólar canadense). Não ocupam peso na carteira (os pesos continuam somando 1.0).
- **Abertura de câmbio:** nova entrada em `DERIVATIVOS_FX` (nome, par, conv, sinal, unidades, entrada, preço de entrada, juros). Se o par não estiver no banco, adicionar o ticker em `YAHOO_TICKERS` (ex.: `EURBRL=X`). Aumento de posição = nova entrada com a data e o preço do aumento.
- **Encerramento de câmbio:** preencher `saida` e, se houver boleta, `preco_saida` (o dia da saída usa o preço de saída; com `preco_saida` vazio, usa o fechamento do dia). **Não lançar P&L**: ele já entrou aos poucos. Realização parcial: fechar a entrada e abrir outra com as unidades que sobraram.
- `GET /api/derivativos-cambio` mostra o resultado acumulado de cada posição.

**Outros derivativos (juros, SONIA, IRS, opções)** continuam **fora da cota** no dia a dia. Eles ficam no Hub (card, tabela e `DERIV_TESE`) e no dicionário `FUTUROS` do `main.py` (meramente informativo). O resultado só entra na cota quando é lançado.

**Abertura:** atualizar o Hub (card no Dashboard, tabela da aba Carteira e `DERIV_TESE`) com entrada, estrutura, nocional, alvo, stop e o impacto estimado em % do PL. Opcionalmente, registrar em `FUTUROS`.

**Encerramento ou realização parcial:**
1. Calcular o P&L em R$. Moeda estrangeira: multiplicar pelo câmbio do dia.
2. Rodar `lancar_pl_derivativo.py` com a data (dia útil) e o P&L. O script ajusta o dia e reescala os dias seguintes.
3. No Hub, marcar como encerrado (opacity 0,45, line-through, pill "Encerrado", resultado em verde ou vermelho com sinal).
4. Registrar o resultado em `estado_atual_fundo.md` (derivativos encerrados).

**Fórmulas úteis:**
- DI futuro: `PU = 100.000 / (1 + taxa)^(du/252)`, com `du` contado na data de **saída**. Posição vendida em taxa ganha quando a taxa cai, porque o PU sobe.
- Futuro de juros de 3 meses (ex.: SONIA): preço = 100 − taxa. Comprado ganha quando a taxa cai. P&L = Δbps × sensibilidade por bp (ex.: £750/bp para 30 contratos).
- IRS: P&L ≈ Δspread × DV01 da perna.
- Impacto no fundo = P&L em R$ ÷ (cota × 10M).

---

## 4. Fechamento do mês

1. `diagnostico.py`: conferir que a cota do último dia útil existe, que não há cota em feriado e que não há salto estranho.
2. Lançar qualquer P&L de derivativo do mês **antes** de fechar.
3. Cadastrar o CDI do mês: `PUT /api/cdi?mes=AAAA-MM&taxa=0.0107`.
4. `gerar_arrays_hub.py` e colar no Hub: `MONTHLY_FUND`, `MONTHLY_CDI`, `MONTHLY_LABELS`, `MESES_DISPONIVEIS` e `MESES_LABELS`.
5. Publicar o Hub novo no GitHub.
6. Abrir a atribuição do mês no Hub (clicar na barra) e verificar se algum ativo está com variação absurda (item 1 de `problemas_frequentes.md`).

---

## 5. Carta do Gestor (mensal)

- A carta é dividida em seções por região ou tema (EUA, Brasil, Externo — Reino Unido, Japão, Europa, China —, performance e posicionamento do fundo). Os membros escrevem partes e o gestor consolida.
- **Como o Claude ajuda:** pesquisa na web os dados do mês (inflação, atividade, política monetária e fiscal, mercado) e escreve no tom das cartas anteriores. O tom é prosa corrida, técnico e objetivo, com números e datas exatos, sem bullet points no corpo do texto. Cada seção vem com uma lista de fontes com link e um "Próximos passos" para a carta seguinte.
- Salvar cada texto no projeto como `claude/carta_gestor_<mes>_<ano>_<tema>.md`. As cartas de agosto, setembro e outubro de 2026 estão no projeto como referência de estilo.
- A seção de performance usa os números do banco: retorno do mês, acumulado, CDI e atribuição.

---

## 6. Lâmina

O objetivo de longo prazo é uma lâmina no padrão da **Impactus UFRJ** (`Lamina Impactus UFRJ.pdf` no projeto). Os dados vêm de `/api/metricas`, `/api/carteira` e `/api/atribuicao`. Ainda está em construção.

---

## 7. Comitê semanal e capacitação

- O comitê revisa o panorama macro (EUA, Brasil, Zona do Euro e China), a agenda dos bancos centrais (Fed, BCB, BCE e BoE), as posições (performance, stops e aumentos) e as novas teses. Essa é a pauta da aba Comitê e do card "Agenda do comitê".
- Há um roteiro de capacitação em macroeconomia para trainees no projeto (`claude/roteiro_capacitacao_macroeconomia.md`).
- Lembrete: atas e teses digitadas no Hub **não ficam salvas** (ver infra, limitações).
