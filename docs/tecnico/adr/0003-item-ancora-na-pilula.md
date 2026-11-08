# ADR 0003 — Item âncora: uma exceção à regra dos 40% por tema

- **Data:** 07/11/2026
- **Status:** aceita
- **Relaciona-se a:** regras da pílula no `CLAUDE.md` e no `negocio.md` (tempo, diversidade, mistura de formatos)

## Contexto

As regras da pílula diziam: soma entre 30 e 60 min e no máximo 40% do tempo num único tema. Juntas, elas implicam que **nenhum item com mais de 24 min pode entrar**, porque sozinho ele já passaria de 40% até numa pílula de 60 min (0,4 × 60 = 24).

Na primeira pílula real (03/11/2026), isso excluiu **todos os 6 vídeos** coletados (27 a 68 min) e **todos os 20 papers** (estimados em 30 min). A regra "pelo menos um vídeo por dia, quando houver material bom" ficou impossível de cumprir, e o Opus gastou duas tentativas extras tentando incluir um vídeo que não cabia.

## Decisão

Cada pílula pode ter **no máximo 1 item âncora**:

- **O que é:** um item com **mais de 24 e no máximo 40 min**, em geral uma palestra ou um paper.
- **A exceção:** o âncora fica **isento da regra dos 40%**, mas **nenhum outro item pode ser do mesmo tema** que ele. Os demais temas continuam limitados a 40% do tempo total.
- **O resto não muda:** total de 30 a 60 min, até 2 itens por fonte, até 1 paper, nada repetido.
- **Itens acima de 40 min** continuam fora, porque não cabem com outros itens dentro de 60 min.

Exemplo válido: uma palestra de 35 min sobre engenharia de software, um texto de 10 min sobre agentes e um de 8 min sobre evolução da IA, somando 53 min.

## Consequências

- **Profundidade:** vídeos e papers de até 40 min voltam a ser candidatos, e a pílula pode ganhar um conteúdo mais aprofundado sem perder a variedade, porque o resto cobre outros temas.
- **Implementação:**
  - **Validador:** a regra fica em `agents/validator/rules.py` (`ANCHOR_MAX_MINUTES`, `is_anchor`).
  - **Correção em código:** continua aceitando só o que o validador aprova.
  - **Prompt da curadoria:** passou para a v2 (`agents/prompts/curator_v2.md`), e a v1 ficou no histórico.
- **Revisar** se, na prática, os âncoras dominarem as pílulas ou se o teto de 40 min se mostrar curto ou longo demais.
