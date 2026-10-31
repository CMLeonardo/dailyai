# Documento técnico

## Visão geral da arquitetura

&#91;embedded content: arquitetura · fontes, MCP, agentes, banco e app\]

A geração e o uso são desacoplados pelo banco: se o pipeline falhar, o app continua funcionando e a ofensiva segue registrando estudos.

## Stack

| Camada | Tecnologia | Papel |
| --- | --- | --- |
| Front | Next.js (App Router) + PWA (service worker, manifest, Web Push) | Pílula, sessões de estudo, ofensiva, painel |
| API | FastAPI (Python 3.12) | Contas, pílulas, sessões, ofensiva, inscrição de push |
| Agentes | Claude Agent SDK (Python) | Orquestrador, coletores, triagem, curadoria |
| Conectores | Servidores MCP próprios (Python, FastMCP) | YouTube, LinkedIn via busca, feeds RSS, Hacker News, Reddit, dev.to, arXiv |
| Banco | PostgreSQL 16 | Dados da aplicação e histórico de conteúdo |
| Agendamento | APScheduler no container worker | Geração às 5h, push às 9h, fechamento de ofensiva |
| Push | Web Push com chaves VAPID (pywebpush) | Notificação diária |
| Infra | Docker Compose, Tailscale | Execução local e acesso HTTPS privado pelo celular |
| Qualidade | pytest, ruff, mypy, Playwright, gitleaks | Testes, lint, tipos, E2E, varredura de segredos |

## Agentes e divisão de modelos

O modelo mais forte só entra na decisão final; todo o trabalho de volume é feito por código ou pelo Haiku.

| Etapa | Executor | Entrada → saída |
| --- | --- | --- |
| Coleta | Código (sem IA) chamando os MCPs | Fontes → \~150–300 itens brutos do dia |
| Normalização e deduplicação | Código | URL canônica + hash do título; remove o que já foi sugerido |
| Estimativa de tempo | Código | Palavras ÷ 230 para texto; duração real para vídeo |
| Triagem | Haiku | Item → relevante? tema, nível, idioma, nota 0–10 |
| Busca complementar | Sonnet com busca web | Lacunas da coleta (inclui artigos do LinkedIn) |
| Resumo | Haiku | Os \~30 melhores → resumo de 2–3 linhas em português |
| Curadoria final | Opus (alternativa: Sonnet) | \~30 candidatos + histórico + feedback → pílula de 30–60 min |
| Abertura do dia | Sonnet | Pílula → parágrafo de destaque |
| Validação | Código | Confere tempo, diversidade, links e repetição; reprocessa se falhar |

Controles de consumo da cota Pro:

- Uma execução por dia, às 5h, num único lote.
- Limite de turnos e de itens por agente, definidos em `config/agents.yaml`.
- O modelo de cada etapa vem do mesmo arquivo, então trocar Opus por Sonnet não exige mudar código.
- Cada execução grava os tokens consumidos por etapa, para acompanhar a meta de 40%.
- Prompts versionados em `agents/prompts/`, com instruções fixas no início para aproveitar cache.

## Fontes e conectores

Todas as fontes da fase pessoal são gratuitas. Cada uma fica atrás de uma interface comum (`fetch(since) → list[Item]`), e a falha de uma não interrompe as outras.

| Fonte | Acesso | Autenticação | Observação |
| --- | --- | --- | --- |
| YouTube | YouTube Data API v3 via MCP | Chave de API do Google Cloud | Cota gratuita diária; busca custa mais que listar canais, então prioriza canais curados |
| LinkedIn | Busca web restrita a artigos públicos (Pulse) | Nenhuma | API oficial não permite ler posts de terceiros |
| Blogs e newsletters | RSS | Nenhuma | Lista curada editável em `config/sources.yaml` |
| Hacker News | API pública | Nenhuma | Filtra por pontuação e palavras-chave |
| Reddit | RSS dos subreddits | Nenhuma | r/ExperiencedDevs, r/LocalLLaMA, r/MachineLearning, r/softwarearchitecture |
| dev.to | API pública | Nenhuma | Tags: ai, agents, architecture, llm |
| arXiv e Hugging Face Papers | API / RSS | Nenhuma | No máximo 1 paper por dia |
| Web em geral | Ferramenta de busca do Claude | Assinatura | Cobre lançamentos fora dos feeds |

Lista inicial de feeds (internacionais): blogs da Anthropic, OpenAI, Google DeepMind e GitHub; Martin Fowler; InfoQ; Thoughtworks Technology Radar; Simon Willison; Latent Space; The Pragmatic Engineer.

Fontes brasileiras: a lista será montada e validada na Fase 1, com canais e newsletters nacionais de engenharia de software e IA, cada um conferido antes de entrar no `sources.yaml`.

## Modelo de dados

O conteúdo é global (coletado uma vez por dia); tudo que é do usuário carrega `user_id`, já preparado para várias contas.

| Tabela | Campos principais | Escopo |
| --- | --- | --- |
| `users` | id, nome, email, senha\_hash, fuso, hora\_push, temas, criado\_em | Usuário |
| `push_subscriptions` | id, user\_id, endpoint, chaves p256dh/auth (criptografadas), ativo | Usuário |
| `sources` | id, tipo, nome, url, idioma, ativo, peso | Global |
| `content_items` | id, source\_id, url\_canonica, hash, titulo, autor, publicado\_em, formato, idioma, minutos, tema, nivel, nota, resumo\_pt | Global |
| `digests` | id, user\_id, data, status, minutos\_total, abertura, gerado\_em | Usuário |
| `digest_items` | digest\_id, item\_id, ordem, motivo, consumido\_em, feedback | Usuário |
| `study_sessions` | id, user\_id, inicio, fim, minutos, dia\_local, fechada\_auto | Usuário |
| `session_topics` | session\_id, tema | Usuário |
| `daily_study` | user\_id, dia\_local, minutos, valido (≥ 15) | Usuário |
| `streaks` | user\_id, atual, recorde, ultimo\_dia\_valido, dias\_sem\_estudo | Usuário |
| `agent_runs` | id, inicio, fim, status, tokens por etapa, erro | Global |

Índices únicos: `content_items(url_canonica)`, `digests(user_id, data)`, `daily_study(user_id, dia_local)`. Migrações com Alembic.

## Algoritmo da ofensiva

Um job roda às 00:05 no fuso de cada usuário e fecha o dia anterior. O dia em andamento é atualizado em tempo real a cada sessão finalizada, para o painel já mostrar +1 assim que o usuário passa de 15 min.

```python
def fechar_dia(user, dia):
    minutos = soma_sessoes(user, dia)          # sessões que começaram no dia local
    s = streak_de(user)
    if minutos >= 15:
        if s.ultimo_dia_valido != dia:          # ainda não contado em tempo real
            s.atual += 1
            s.ultimo_dia_valido = dia
        s.dias_sem_estudo = 0
    else:
        s.dias_sem_estudo += 1
        if s.dias_sem_estudo >= 3:
            s.atual = 0                        # zera no 3º dia seguido
    s.recorde = max(s.recorde, s.atual)
```

Casos de teste obrigatórios: 1 e 2 dias sem estudo (congela), 3 dias (zera), duas sessões de 10 min no mesmo dia (conta), sessão atravessando a meia-noite, troca de horário de verão e sessão fechada automaticamente após 4 horas.

## Segurança e segredos

Nenhum segredo entra no código, na imagem Docker ou no Git; todos são lidos em tempo de execução.

| Segredo | Onde fica | Quem usa |
| --- | --- | --- |
| CLAUDE\_CODE\_OAUTH\_TOKEN | Docker secret (arquivo fora do repositório) | Worker de agentes |
| YOUTUBE\_API\_KEY | Docker secret | MCP do YouTube |
| VAPID\_PRIVATE\_KEY | Docker secret | Envio de push |
| JWT\_SECRET | Docker secret | API |
| POSTGRES\_PASSWORD | Docker secret | Banco e API |
| DATA\_ENCRYPTION\_KEY | Docker secret | Criptografia de campos sensíveis no banco |

Regras:

- `.env` e a pasta `secrets/` no `.gitignore`; só `.env.example` sem valores é versionado.
- `gitleaks` como pre-commit e no CI, bloqueando commit com segredo.
- O worker não inicia se `ANTHROPIC_API_KEY` estiver definida, para não trocar a cobrança para a API.
- Logs passam por um filtro que mascara tokens, chaves e e-mails.
- Senhas com Argon2; sessão por JWT de vida curta (15 min) com refresh token em cookie httpOnly, Secure e SameSite=Strict.
- Chaves de inscrição de push criptografadas no banco.
- Banco e API sem porta exposta na internet; acesso externo só pela rede Tailscale.
- Containers rodam com usuário sem privilégios e sistema de arquivos somente leitura onde possível.
- Rotação: token OAuth do Claude a cada ano (validade dele) ou imediatamente em caso de suspeita; demais chaves a cada 6 meses.

## Estrutura de pastas

Um monorepo, com front, API, agentes e conectores separados por pasta e configuração fora do código.

```text
dailyai/
├── apps/
│   ├── web/                 # Next.js PWA (páginas, service worker, push)
│   └── api/                 # FastAPI
│       ├── routers/         # auth, digests, sessions, streaks, push
│       ├── services/        # regras de negócio (ofensiva, sessões)
│       ├── models/          # SQLAlchemy
│       └── migrations/      # Alembic
├── agents/
│   ├── orchestrator/        # pipeline diário e agendamento
│   ├── collectors/          # código de coleta por fonte
│   ├── triage/              # Haiku: relevância e classificação
│   ├── summarizer/          # Haiku: resumos em português
│   ├── curator/             # Opus/Sonnet: montagem da pílula
│   ├── validator/           # checagens de tempo, diversidade, links
│   └── prompts/             # prompts versionados
├── mcp-servers/
│   ├── youtube/
│   ├── feeds/               # RSS, Hacker News, Reddit, dev.to, arXiv
│   └── linkedin-search/
├── config/
│   ├── agents.yaml          # modelo, turnos e limites por etapa
│   └── sources.yaml         # fontes e pesos
├── infra/
│   ├── docker-compose.yml
│   ├── docker/              # Dockerfiles por serviço
│   └── secrets/             # ignorado pelo Git
├── docs/
│   ├── negocio/
│   └── tecnico/
│       └── adr/             # registros de decisão
├── tests/
├── .env.example
├── .gitleaks.toml
└── .pre-commit-config.yaml
```

## Infra e deploy

Tudo roda com `docker compose` no computador com Windows 10 (Docker Desktop sobre WSL2), e o mesmo compose vai para o Ubuntu Server depois sem mudanças.

| Serviço | Imagem | Porta exposta |
| --- | --- | --- |
| web | Next.js (build de produção) | Só na rede Tailscale |
| api | FastAPI + Uvicorn | Interna |
| worker | Python + Agent SDK + Claude Code CLI + APScheduler | Nenhuma |
| mcp-\* | Um container por servidor MCP | Interna |
| db | postgres:16 com volume persistente | Interna |

Acesso pelo celular: o computador entra na rede Tailscale, que fornece um nome fixo com certificado HTTPS. Só os aparelhos do dono enxergam o app, e o PWA e o push funcionam porque há HTTPS.

Operação:

- Backup diário do banco (`pg_dump`) para uma pasta fora do container.
- Containers com `restart: unless-stopped` e o Docker Desktop iniciando com o Windows.
- Se o computador estava desligado às 5h, o worker gera a pílula assim que voltar.
- Na migração para Ubuntu Server: instalar Docker e Tailscale, copiar `infra/` e `secrets/`, restaurar o backup.

## Roadmap

&#91;embedded content: roadmap · 5 fases, 4 critérios de saída\]

A Fase 1 entrega valor sozinha: a pílula já pode ser lida antes de existirem login, ofensiva e push.

## Registro de decisões

Todas tomadas em 31/10/2026; cada uma vira um ADR em `docs/tecnico/adr/` na Fase 1.

| # | Decisão | Motivo | Alternativa descartada |
| --- | --- | --- | --- |
| 1 | PWA como único canal de entrega | Instalável, push nativo, sem loja | Discord, WhatsApp, app nativo |
| 2 | Uso pessoal primeiro, com a assinatura Pro | Zero custo extra com IA | Chave de API paga desde o início |
| 3 | Dados com `user_id` desde o início | Abrir para várias contas sem refazer o banco | Esquema de usuário único |
| 4 | Haiku no volume, Opus só na curadoria | Economia de cota com qualidade na decisão | Um único modelo para tudo |
| 5 | Instagram e X fora | API restrita (Instagram) e paga por uso (X) | Scraping |
| 6 | LinkedIn só por artigos públicos via busca | API oficial não lê posts de terceiros | API do LinkedIn, scraping |
| 7 | Interface e resumos em português, fontes mistas | Mais cobertura sem perder leitura fácil | Só fontes em inglês |
| 8 | Ofensiva zera só no 3º dia seguido sem estudo | Tolerância a imprevistos sem perder o hábito | Zerar no primeiro dia perdido |
| 9 | Docker Compose no Windows 10, depois Ubuntu Server | Usa o hardware disponível, migração simples | Nuvem paga |
| 10 | Acesso externo só via Tailscale | HTTPS e privacidade sem expor portas | Cloudflare Tunnel público |
