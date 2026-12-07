# DailyAI

**Uma pílula diária de 30 a 60 minutos sobre IA e engenharia de software, escolhida por agentes de IA e pronta no celular quando você acorda.**

A área muda toda semana e as fontes são muitas: acompanhar tudo toma mais tempo do que estudar. O DailyAI faz a garimpagem de madrugada. Ele coleta centenas de itens de blogs, newsletters, YouTube, Hacker News, Reddit, dev.to, arXiv e LinkedIn, deixa a IA escolher o que vale a pena, resume em português e monta um pacote do tamanho certo. Você só abre o app, estuda e registra o tempo; a ofensiva transforma isso em hábito.

<p align="center">
  <img src="docs/images/app-hoje.png" width="230" alt="Tela Hoje: ofensiva, botão Iniciar estudo, destaque do dia e itens da pílula">
  <img src="docs/images/app-estudando.png" width="230" alt="Sessão de estudo em andamento com cronômetro">
  <img src="docs/images/app-painel.png" width="230" alt="Painel com ofensiva, recorde, horas, calendário e minutos por dia">
</p>

## Sumário

- [Como funciona](#como-funciona)
- [A pílula diária](#a-pílula-diária)
- [Usando o app](#usando-o-app)
- [Arquitetura](#arquitetura)
- [Começando](#começando)
- [Comandos do dia a dia](#comandos-do-dia-a-dia)
- [Configuração](#configuração)
- [Testes e qualidade](#testes-e-qualidade)
- [Segurança](#segurança)
- [Estrutura do repositório](#estrutura-do-repositório)
- [Status e roadmap](#status-e-roadmap)
- [Decisões de arquitetura](#decisões-de-arquitetura)

## Como funciona

![Pipeline do DailyAI: fontes, coleta, triagem, resumo, curadoria, validação, abertura e entrega](docs/images/pipeline.svg)

Todo dia às 5h o worker roda o pipeline em um único lote. O modelo mais forte só entra na decisão final; o trabalho de volume é feito por código ou pelo Haiku, para caber na cota da assinatura.

| Etapa | Quem faz | O que acontece |
| --- | --- | --- |
| 1. Coleta | Código, via servidores MCP | Busca ~150–300 itens das fontes; a falha de uma fonte não derruba as outras |
| 2. Normalização | Código | URL canônica + hash do título, remove o que já apareceu, estima o tempo (texto a ~230 palavras/min, vídeo pela duração real) |
| 3. Triagem | Haiku | Para cada item: é relevante? Qual tema, nível, idioma e nota de 0 a 10 |
| 4. Resumo | Haiku | Os ~30 melhores ganham um resumo de 2–3 linhas em português |
| 5. Curadoria | Opus (Sonnet como alternativa) | Monta a pílula de 30–60 min e explica por que cada item entrou |
| 6. Validação | Código | Confere as regras abaixo; se algo falhar, repara ou pede nova curadoria (até 3 tentativas) |
| 7. Abertura | Sonnet | Um parágrafo curto com o destaque mais importante do dia |

Geração e uso são desacoplados pelo banco: se o pipeline falhar num dia, o app continua funcionando e a ofensiva segue valendo.

## A pílula diária

Cinco temas, todos centrados em como a IA está mudando o desenvolvimento de software:

| Tema | O que cobre |
| --- | --- |
| Evolução da IA | Novos modelos, lançamentos, pesquisa e tendências |
| Agentes de IA | Frameworks, MCP, sistemas multiagentes, padrões e casos reais |
| Engenharia de software | Arquitetura, qualidade, práticas de time e carreira |
| Desenvolvimento de software | Linguagens, ferramentas e o uso de IA no dia a dia do dev |
| Metodologias emergentes | Spec-Driven Development, AI First e novos fluxos de trabalho |

Regras que toda pílula cumpre (checadas em código, não só no prompt):

- **Tempo:** soma estimada entre 30 e 60 minutos.
- **Diversidade:** no máximo 40% do tempo num tema e 2 itens da mesma fonte.
- **Item âncora:** uma palestra ou paper de 25–40 min pode passar dos 40%, desde que nenhum outro item seja do mesmo tema ([ADR 0003](docs/tecnico/adr/0003-item-ancora-na-pilula.md)).
- **Papers:** no máximo 1 por dia.
- **Sem repetição:** nada que já saiu numa pílula anterior.
- **Idioma:** fontes em português e inglês; todo resumo e explicação em português.

Cada item mostra título, fonte, formato, tempo, tema, nível, resumo e o motivo de ter sido escolhido.

## Usando o app

O app é um PWA: abra pelo navegador do celular e instale na tela inicial.

**Hoje** mostra a pílula do dia e o cartão de estudo:

1. Toque em **Iniciar estudo**. O cronômetro começa.
2. Leia ou assista os itens; **Abrir** leva à fonte original.
3. Toque em **Finalizar estudo**, marque os temas que estudou e **Salvar**.

<p align="center">
  <img src="docs/images/app-temas.png" width="260" alt="Ao finalizar, o app pergunta quais temas foram estudados">
  <img src="docs/images/app-sessoes.png" width="260" alt="Calendário, minutos por dia e sessões recentes com correção de duração">
</p>

**Ofensiva:** um dia conta quando a soma das sessões chega a 15 minutos. Um ou dois dias seguidos sem estudo congelam a ofensiva; só o terceiro zera. O recorde e o histórico nunca são apagados.

| Situação | Efeito |
| --- | --- |
| Dia com 15 min ou mais | +1 dia |
| 1º ou 2º dia seguido abaixo de 15 min | Congelada: não sobe nem zera |
| 3º dia seguido abaixo de 15 min | Zera (recorde guardado) |

O dia segue o fuso do usuário (padrão America/Sao_Paulo). Uma sessão que atravessa a meia-noite conta no dia em que começou, e uma sessão esquecida aberta fecha sozinha após 4 horas; no **Painel** dá para corrigir a duração.

**Painel** mostra ofensiva atual, recorde, total de horas, o calendário das últimas 12 semanas, minutos por dia, temas estudados e sessões recentes.

> As telas estão no ramo `feature/ofensiva-telas`, ainda em revisão. As capturas usam os dados de exemplo dos testes E2E.

## Arquitetura

| Camada | Tecnologia | Papel |
| --- | --- | --- |
| Front | Next.js (App Router) + PWA | Pílula, sessões de estudo, ofensiva, painel |
| API | FastAPI (Python 3.12), SQLAlchemy, Alembic | Pílulas, sessões, ofensiva |
| Agentes | Claude Agent SDK (Python) | Triagem, resumo, curadoria, abertura |
| Conectores | Servidores MCP próprios (FastMCP) | Feeds RSS, Hacker News, dev.to, YouTube, LinkedIn |
| Banco | PostgreSQL 16 | Conteúdo global + dados por usuário (`user_id` em tudo) |
| Agendamento | APScheduler no worker | Pílula às 5h, fechamento do dia |
| Infra | Docker Compose + Tailscale | Roda na máquina do dono; o celular acessa por HTTPS privado |
| Qualidade | pytest, ruff, mypy, Playwright, gitleaks | Testes, lint, tipos, E2E, varredura de segredos |

A IA roda na assinatura **Claude Pro** via `CLAUDE_CODE_OAUTH_TOKEN` ([ADR 0001](docs/tecnico/adr/0001-autenticacao-ia-token-pro.md)). O worker se recusa a iniciar se `ANTHROPIC_API_KEY` ou `ANTHROPIC_AUTH_TOKEN` existir no ambiente, para que o uso nunca passe a ser cobrado por token sem querer. Cada execução grava em `agent_runs` os tokens consumidos por etapa.

Documentação completa: [negócio](docs/negocio/negocio.md) e [técnica](docs/tecnico/tecnico.md).

## Começando

**Pré-requisitos:** Docker Desktop (no Windows, sobre WSL2), uma assinatura Claude Pro e uma chave gratuita da YouTube Data API v3.

1. Clone o repositório e copie as configurações:

   ```powershell
   git clone https://github.com/CMLeonardo/dailyai.git
   cd dailyai
   Copy-Item .env.example .env   # preencha POSTGRES_DB, POSTGRES_USER, TZ, LOG_LEVEL
   ```

2. Crie os segredos como arquivos em `infra/secrets/` (a pasta é ignorada pelo Git):

   | Arquivo | Conteúdo |
   | --- | --- |
   | `postgres_password.txt` | Senha do banco |
   | `claude_code_oauth_token.txt` | Token gerado com `claude setup-token` |
   | `youtube_api_key.txt` | Chave da YouTube Data API v3 |

3. Suba tudo. As migrações rodam antes, no serviço `migrate`:

   ```powershell
   docker compose -f infra/docker-compose.yml --env-file .env up -d --build
   docker compose -f infra/docker-compose.yml ps -a   # migrate deve estar "Exited (0)"
   ```

4. Cadastre o dono (uma vez):

   ```powershell
   docker compose -f infra/docker-compose.yml run --rm worker python -m agents.orchestrator.users add --name "Seu nome"
   ```

5. Gere a primeira pílula manualmente (depois o agendador faz isso às 5h):

   ```powershell
   docker compose -f infra/docker-compose.yml run --rm worker python -m agents.orchestrator.collect
   docker compose -f infra/docker-compose.yml run --rm worker python -m agents.orchestrator.enrich
   docker compose -f infra/docker-compose.yml run --rm worker python -m agents.orchestrator.curate
   docker compose -f infra/docker-compose.yml run --rm worker python -m agents.orchestrator.show_digest
   ```

## Comandos do dia a dia

Todos rodam da raiz do repositório. Prefixo: `docker compose -f infra/docker-compose.yml run --rm worker python -m`.

| Comando | O que faz | Usa a cota do Claude? |
| --- | --- | --- |
| `agents.orchestrator.smoke` | Testa a conexão com o Agent SDK | Sim (mínima) |
| `agents.orchestrator.collect` | Coleta das fontes. Opções: `--since-hours 36`, `--page-limit 60` | Não |
| `agents.orchestrator.enrich` | Triagem e resumo com Haiku. Opção: `--only triage` ou `--only summarizer` | Sim |
| `agents.orchestrator.curate` | Monta a pílula (curadoria, validação, abertura). Opções: `--date AAAA-MM-DD`, `--force` | Sim |
| `agents.orchestrator.show_digest` | Mostra a pílula no terminal. Opção: `--date AAAA-MM-DD` | Não |
| `agents.orchestrator.users add\|list` | Cadastra ou lista usuários. Opções: `--timezone`, `--push-hour` | Não |

A API fica só na rede interna do compose:

```powershell
docker compose -f infra/docker-compose.yml exec api python -c "import urllib.request;print(urllib.request.urlopen('http://localhost:8000/digests/today').read().decode())"
```

Mais consultas úteis (itens por fonte, resultado da triagem, consumo por execução) estão no [CLAUDE.md](CLAUDE.md#comandos).

## Configuração

Nada de modelo, limite ou fonte fica no código.

**`config/agents.yaml`**: modelo, turnos, itens e tamanho de lote de cada etapa. Para trocar a curadoria de Opus para Sonnet basta mudar uma linha:

```yaml
stages:
  triage:
    model: claude-haiku-5-5
    max_items: 300
    batch_size: 25
  curator:
    model: claude-opus-5-5   # ou claude-sonnet-5-5
    max_items: 30
```

**`config/sources.yaml`**: as fontes, cada uma com tipo (`rss`, `hackernews`, `devto`, `youtube`, `linkedin`), idioma, peso, limite de itens e formato:

```yaml
sources:
  - {type: rss, name: martin-fowler, url: "https://martinfowler.com/feed.atom"}
  - {type: rss, name: arxiv-cs-se, url: "https://rss.arxiv.org/rss/cs.SE", format: paper, default_minutes: 30}
```

Antes de cadastrar um canal do YouTube, confira o ID e o último upload:

```powershell
docker compose -f infra/docker-compose.yml run --rm --no-deps mcp-youtube python -m youtube_server.resolve @GOTO- @InfoQ
```

## Testes e qualidade

```powershell
# Testes (banco dailyai_test criado sozinho; sem chamadas reais)
docker compose -f infra/docker-compose.yml --env-file .env run --rm --build tests

# Lint e tipos
docker compose -f infra/docker-compose.yml --env-file .env run --rm tests sh -c "ruff check . && ruff format --check . && mypy apps agents mcp-servers/feeds/feeds_server mcp-servers/youtube/youtube_server mcp-servers/linkedin-search/linkedin_server tests"
```

Os testes marcados `live` (chamada real ao Claude) e `network` (sites reais das fontes) ficam de fora por padrão; rode com `pytest -m live` ou `pytest -m network`.

## Segurança

- Nenhum segredo no código, na imagem ou no Git: são Docker secrets lidos em tempo de execução, e só o `.env.example` sem valores é versionado.
- `gitleaks` roda no pre-commit (`python -m pre_commit install`).
- Logs passam por um filtro que mascara tokens, chaves e e-mails.
- Banco e API sem portas expostas; o acesso externo é só pela rede Tailscale.
- O download de páginas é protegido contra DNS rebinding e endereços internos.

## Estrutura do repositório

```text
dailyai/
├── agents/            # pipeline: collectors, triage, summarizer, curator, validator, orchestrator, prompts
├── apps/
│   ├── api/           # FastAPI: models, routers, services, migrations (Alembic)
│   └── web/           # PWA em Next.js
├── mcp-servers/       # feeds, youtube, linkedin-search (FastMCP)
├── config/            # agents.yaml e sources.yaml
├── infra/             # docker-compose.yml, Dockerfiles, secrets/ (ignorado)
├── docs/              # negócio, técnico, ADRs e imagens
└── tests/             # unit, api, feeds, validator, live, network
```

## Status e roadmap

Projeto pessoal, de um único usuário, mas com `user_id` em toda tabela para abrir a outras contas sem refazer o banco.

- [x] Coleta de conteúdo via MCP (feeds, Hacker News, dev.to, YouTube, LinkedIn)
- [x] Triagem e resumos com Haiku
- [x] Curadoria com Opus, validação por regras, abertura e API de leitura
- [ ] PWA instalável e agendamento às 5h (em revisão: `feature/pwa`)
- [ ] Sessões de estudo, ofensiva e telas Hoje/Painel (em revisão: `feature/ofensiva-telas`)
- [ ] Login (JWT + refresh token) e push diário às 9h
- [ ] Feedback por item (👍/👎) ajustando o peso de temas e fontes
- [ ] Multiusuário com chave de API própria

## Decisões de arquitetura

| ADR | Decisão |
| --- | --- |
| [0001](docs/tecnico/adr/0001-autenticacao-ia-token-pro.md) | IA autenticada pelo token da assinatura Pro, nunca por chave de API nesta fase |
| [0002](docs/tecnico/adr/0002-busca-linkedin-via-mcp-com-claude.md) | LinkedIn só por artigos públicos, via busca web do Claude dentro de um MCP |
| [0003](docs/tecnico/adr/0003-item-ancora-na-pilula.md) | Um item âncora por pílula pode passar do limite de 40% por tema |
