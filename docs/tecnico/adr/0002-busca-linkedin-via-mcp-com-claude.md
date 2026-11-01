# ADR 0002 — Busca do LinkedIn por um MCP que usa o Claude

- **Data:** 01/11/2026
- **Status:** aceita
- **Relaciona-se a:** decisão nº 6 do `tecnico.md` ("LinkedIn só por artigos públicos via busca") e ADR 0001

## Contexto

O `tecnico.md` tem duas pistas sobre como buscar os artigos do LinkedIn, e elas não batem:

- A **estrutura de pastas** prevê um servidor MCP próprio em `mcp-servers/linkedin-search/`.
- A **tabela de agentes** põe os artigos do LinkedIn na **busca complementar**, feita pelo **Sonnet com busca web**.

Um MCP feito só de código precisaria de uma API de busca, e não existe uma que seja gratuita e oficial:

- a Bing Search API foi descontinuada;
- a busca programável do Google é paga e limitada;
- APIs como a Brave Search exigem chave e são de outro fornecedor.

A API oficial do LinkedIn não lê posts de terceiros, e scraping está descartado.

## Decisão

O MCP `linkedin-search` existe, como na estrutura de pastas, e sua ferramenta `search_linkedin_articles` faz a busca com o Claude, como na tabela de agentes:

- **Execução:** um `query()` do Agent SDK com o modelo da etapa `linkedin_search` do `config/agents.yaml` (Sonnet), apenas com a ferramenta `WebSearch` e com saída estruturada (JSON Schema).
- **Autenticação:** o mesmo token OAuth do Pro do worker, por Docker secret. Vale a mesma trava contra `ANTHROPIC_API_KEY` e `ANTHROPIC_AUTH_TOKEN` (ADR 0001).
- **Resultados não confiáveis:** o prompt manda tratar o texto dos resultados como dado. O código aceita apenas URLs `https://<sub>.linkedin.com/pulse/<slug>`, normalizadas para `https://www.linkedin.com/pulse/<slug>`, e descarta duplicadas, sem título ou antigas demais.
- **Banco:** o MCP não acessa o banco. Ele devolve o uso de tokens, e o worker grava em `agent_runs` (stage `linkedin_search`).

## Consequências

- **Cota:** a busca gasta cota do Pro, com uma sessão do Sonnet por execução da coleta, limitada por `max_turns` e `max_items` no `agents.yaml`.
- **Reuso:** a etapa de busca complementar, quando for implementada, pode reaproveitar o mesmo padrão: um MCP com Claude, ferramentas restritas e saída estruturada.
- **Tempo de leitura:** sai da página do artigo (`fetch_article_text` do MCP feeds). Quando o LinkedIn pede login, `minutes` fica vazio.
- **Formato do prompt:** fica versionado em `agents/prompts/linkedin_search_v2.md`, com as instruções fixas no início para aproveitar cache. A v1 descartava todo artigo sem data, porque o resultado da busca quase nunca mostra a data. Na v2, a recência é preferência; a regra de nunca repetir é garantida pela deduplicação por URL.
