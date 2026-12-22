# Prospecta FIM — instruções para o Claude

Fundo multimercado acadêmico do Núcleo de Finanças do Insper (benchmark CDI).
Início em 30/04/2025, cota 1,0, PL R$ 10M (PL = cota × 10M, sem aplicações nem resgates).
Gestor a partir de dez/2026: Bruno Clini. Escreva sempre em português.

## Onde está cada coisa

- **Backend:** este repositório (`nucleo-de-financas/prospecta-backend`), `main.py` (FastAPI + PostgreSQL + APScheduler).
  Roda no Railway, na conta `nucleo-de-financas` (projeto "captivating-smile": serviço `web` + `Postgres`).
  O batimento de cotas é diário, às 18h (America/Sao_Paulo).
  API: https://web-production-9a18564a.up.railway.app
- **Hub (frontend):** `nucleo-de-financas/prospecta-hub`, arquivo único `index.html`, publicado pelo GitHub Pages em
  https://nucleo-de-financas.github.io/prospecta-hub/
- **Migração (16/12/2026):** ninguém tinha acesso à conta `prospectafim` (GitHub e Railway). Os repositórios foram copiados (fork)
  para `nucleo-de-financas`, um backend e um Postgres novos foram criados no Railway do Núcleo, e o banco foi copiado do backend
  antigo (`web-production-5cacc`) pelo endpoint `/api/admin/importar` (protegido por `ADMIN_TOKEN`). A cópia foi conferida
  linha a linha (427 cotas e todos os preços idênticos). O backend e o Hub antigos (`prospectafim/...`) não devem mais ser usados.
- **Documentação completa:** `docs/` (leia `docs/00_LEIA_PRIMEIRO.md` primeiro e `docs/estado_atual_fundo.md` para saber onde o fundo está).
- **Scripts operacionais:** `scripts/` (diagnóstico, P&L de derivativo, cascata, arrays do Hub etc.; ver `docs/ferramentas_scripts.md`).

## Regras que não podem ser quebradas

1. Todo rebalance mexe no `main.py` (nova entrada no fim de `CARTEIRAS`) **e** no Hub (array `CARTEIRA`). Os pesos somam exatamente 1.0 nos dois arquivos. Nunca edite entradas antigas de `CARTEIRAS`.
2. Ativo novo: ticker em `YAHOO_TICKERS` (`.SA` para B3); se o preço estiver em dólar, também em `ATIVOS_USD`; `cls` do Hub precisa ser uma destas classes: `RF Brasil`, `RF Global`, `Ações BR`, `Ações Globais`, `Commodities` ou `Cripto`.
3. Cada ativo tem uma série de preço numa moeda só: IVV é o ETF americano em US$, nunca o IVVB11. BOVA11 é o preço do ETF em R$, nunca os pontos do Ibovespa.
4. Nunca recalcular o histórico. `batimento-historico` apaga ajustes manuais. Âncora mínima: 2026-11-18. Para P&L de derivativo, use `scripts/lancar_pl_derivativo.py` (reescala os dias seguintes).
5. Derivativos de câmbio (lista `DERIVATIVOS_FX` do `main.py`) entram na cota todo dia, pelo batimento: no encerramento, só preencha `saida` e `preco_saida` (não lance P&L, ele já está na cota). Os outros derivativos (juros, SONIA, IRS, opções) não entram sozinhos: o P&L é lançado no encerramento (se cair em feriado, no dia útil anterior).
6. Diagnosticar antes de corrigir; menor correção possível, do dia do problema para frente.
7. Antes de publicar: `python -m py_compile main.py`, conferir as somas dos pesos e rodar `node --check` no JS do Hub. Nada de lixo depois do `</html>`.
8. Mostrar ao gestor o que muda antes de publicar alterações que afetem a cota ou o histórico.
9. Atualizar `docs/estado_atual_fundo.md` a cada rebalance, derivativo aberto ou encerrado e fechamento de mês.
