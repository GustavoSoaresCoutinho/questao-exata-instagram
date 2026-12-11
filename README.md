# Postador do Instagram · Questão Exata

Publica questões do Questão Exata no Instagram, sozinho, pela **API oficial da Meta**
("Instagram API com login do Instagram", sem precisar de Página do Facebook).

- Até 2 posts por dia, com pelo menos 5 horas entre eles e horário que varia.
- Cada post é um carrossel: a questão e, no último quadro, a chamada para a Lupa do Fiscal no site.
- Nunca repete questão (ver `registro/publicadas.json`).
- Começa pausado: só publica com `"ativo": true` no `config.json`.
- O token vale 60 dias e é renovado sozinho toda segunda-feira.

## Arquivos
- `fila/questoes.json` — as questões escolhidas para o Instagram, na ordem em que vão sair.
- `config.json` — liga/desliga, quantidade por dia, cores e hashtags.
- `postador.py` — gera as imagens, publica e renova o token.
- `.github/workflows/` — Publicar (horários automáticos), Testar conexão, Renovar o token e Prévias.
- `previas/` — imagens de prévia geradas a cada mudança na fila (não são publicadas).
- `registro/` — o que já saiu, e o token renovado **criptografado** (`token.enc`).

## Segredo (Settings → Secrets and variables → Actions)
- `IG_ACCESS_TOKEN`: o token gerado no painel da Meta. Nunca coloque o token em nenhum arquivo.
- O `token.enc` só abre com esse segredo. Se um dia o token vencer, gere outro no painel da Meta
  e substitua o segredo: o postador passa a usar o novo na hora.
