# Pacote de passagem de bastão — Prospecta FIM

De **Davi Ferrari** (Diretor de Asset Management até nov/2026) para **Bruno Kline** (gestor do fundo a partir de dez/2026). Data: 01/12/2026.

Este pacote existe para que você e o seu Claude consigam operar o Hub e o backend exatamente do ponto em que paramos, e evoluir a partir daí.

Todos estes arquivos também ficam na pasta `Hub` do OneDrive do Núcleo (`Insper Geral › Núcleo de Finanças › 2026.2 Gestão › Hub`).

## O que tem aqui

| Arquivo | Para quê |
|---|---|
| `prompt_inicial_bruno.md` | Texto para colar nas instruções do seu Projeto no Claude. Ele ensina o Claude a trabalhar do jeito que o fundo precisa. |
| `estado_atual_fundo.md` | Onde o fundo está hoje: carteira, derivativos, histórico, pendências. **Atualizar sempre.** |
| `fluxo_operacional.md` | Rotinas: diária, rebalance, derivativos, fechamento do mês, carta, lâmina |
| `infra_backend_hub.md` | Como o backend e o Hub funcionam por dentro |
| `problemas_frequentes.md` | Tudo o que já quebrou, por que quebrou e como resolver |
| `ferramentas_scripts.md` + pasta `scripts/` | Scripts Python para diagnosticar e corrigir o banco (rodar no seu PC) |
| `main.py` | Backend atual (versão de 01/12/2026) |
| `Prospecta_Hub_46.html` | Hub atual (versão de 01/12/2026) |

## Primeiros passos (na ordem)

1. **Acessos.** Peça ao Davi para ser adicionado como colaborador no repositório do GitHub (o Hub é publicado pelo GitHub Pages desse repositório e o backend faz deploy no Railway a cada push) e no projeto do Railway, que hospeda a API e o PostgreSQL no plano Hobby, pago. Confirme quem paga o Railway daqui para a frente. O login do Hub fica no próprio HTML (`LOGIN_USER` / `LOGIN_PASS`).
2. **Seu Claude.** Crie um Projeto, suba todos os arquivos deste pacote mais as cartas anteriores, a lâmina da Impactus e as planilhas do fundo, e cole o `prompt_inicial_bruno.md` nas instruções.
3. **Ambiente local.** Instale Python com `pip install requests yfinance pandas` e coloque a pasta `scripts/` num lugar fácil. Rode o `diagnostico.py` para ver que tudo conecta.
4. **Deploy da versão de passagem.** Substitua no GitHub o `main.py` e o Hub deste pacote (se o Davi ainda não tiver feito isso) e siga as pendências de `estado_atual_fundo.md`.

## As 5 regras que mais evitam desastre

1. Ativo novo exige mexer no **Hub e no `main.py` juntos**, com os pesos somando 100% nos dois.
2. Um ativo tem **uma série de preço numa moeda só**: IVV em US$, BOVA11 em R$.
3. **Nunca recalcule o histórico inteiro.** Corrija do dia do problema para frente.
4. P&L de derivativo **não entra sozinho** na cota: lance com o script.
5. **Diagnostique antes de corrigir** e guarde o output.
