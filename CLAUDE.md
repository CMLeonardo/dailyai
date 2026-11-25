# DailyAI

PWA que entrega todo dia uma "pílula" de 30–60 min de conteúdo sobre IA e engenharia de software, com registro de estudos e ofensiva.

A especificação completa está em `docs/negocio/negocio.md` e `docs/tecnico/tecnico.md`. Leia os dois antes de qualquer tarefa nova e trate-os como fonte da verdade. Se algo no código contradizer os docs, pare e pergunte.

## Contexto da fase atual

- Uso pessoal, um único usuário, mas TODA tabela de dados do usuário tem `user_id`.
- A IA roda na assinatura Claude Pro via `CLAUDE_CODE_OAUTH_TOKEN` (Claude Agent SDK). Nunca usar `ANTHROPIC_API_KEY` nem `ANTHROPIC_AUTH_TOKEN`; o worker deve recusar iniciar se qualquer uma existir. Ver `docs/tecnico/adr/0001-autenticacao-ia-token-pro.md`.
- Desenvolvimento no Windows 10 com Docker Desktop (WSL2). Tudo roda via `docker compose`.

## Stack

- Front: Next.js (App Router) + PWA (service worker, manifest, Web Push) em `apps/web`
- API: FastAPI (Python 3.12), SQLAlchemy, Alembic em `apps/api`
- Agentes: Claude Agent SDK (Python) em `agents/`
- Conectores: servidores MCP próprios (FastMCP) em `mcp-servers/`
- Banco: PostgreSQL 16
- Agendamento: APScheduler no container worker
- Qualidade: pytest, ruff, mypy, Playwright, gitleaks

## Regras de trabalho

- Trabalhe em fatias pequenas e verificáveis. Ao fim de cada fatia: testes passando, ruff e mypy limpos, e um resumo do que mudou.
- Proponha um plano antes de escrever código em qualquer tarefa com mais de um arquivo.
- Configuração fora do código: modelos e limites em `config/agents.yaml`, fontes em `config/sources.yaml`.
- Cada fonte implementa `fetch(since) -> list[Item]`; a falha de uma fonte nunca derruba o pipeline.
- Volume com código ou Haiku; Sonnet para busca complementar e abertura; Opus só na curadoria final (Sonnet como alternativa, via config).
- Interface, resumos, mensagens de push e textos ao usuário em português do Brasil. Código, nomes de variáveis e commits em inglês.
- Datas do usuário sempre no fuso dele (padrão America/Sao_Paulo), nunca UTC, para regras de dia e ofensiva.

## Regras de negócio que não podem quebrar

- Pílula: soma estimada entre 30 e 60 min; texto a ~230 palavras/min; vídeo pela duração real; no máximo 40% do tempo num tema e 2 itens por fonte; no máximo 1 paper por dia; nada repetido de pílulas anteriores. Exceção: até 1 item âncora (25–40 min) por pílula, isento dos 40%, sem outro item do mesmo tema (ADR 0003).
- Ofensiva: dia válido = soma das sessões do dia >= 15 min. 1º e 2º dia seguidos sem estudo congelam; o 3º zera. Recorde e histórico nunca são apagados. Sessão atravessando a meia-noite conta no dia em que começou; sessão aberta fecha sozinha após 4 h.
- Push diário às 9h no fuso do usuário, com mensagem conforme o estado da ofensiva.

## Segurança (obrigatório)

- Nenhum segredo no código, na imagem Docker ou no Git. Segredos via Docker secrets em `infra/secrets/` (ignorado pelo Git); só `.env.example` sem valores é versionado.
- `gitleaks` no pre-commit. Nunca desative nem contorne.
- Nunca imprima tokens, chaves ou e-mails em logs; use o filtro de mascaramento.
- Senhas com Argon2; JWT de 15 min + refresh token em cookie httpOnly, Secure, SameSite=Strict.
- Banco e API sem portas expostas para fora da rede do compose; acesso externo só via Tailscale.
- Nunca leia, exiba ou edite arquivos dentro de `infra/secrets/`.

## Comandos

Rodar da raiz do repo (PowerShell). Pré-requisitos: `.env` copiado de `.env.example`, e `infra/secrets/postgres_password.txt`, `infra/secrets/claude_code_oauth_token.txt` e `infra/secrets/youtube_api_key.txt` criados pelo dono.

- Subir (aplica as migrações antes, pelo serviço `migrate`): `docker compose -f infra/docker-compose.yml --env-file .env up -d --build`
- Status: `docker compose -f infra/docker-compose.yml ps -a` (`migrate` deve estar `Exited (0)`)
- Health da API: `docker compose -f infra/docker-compose.yml exec api python -c "import urllib.request;print(urllib.request.urlopen('http://localhost:8000/health').read().decode())"`
- Smoke do Agent SDK (gasta cota do Pro): `docker compose -f infra/docker-compose.yml run --rm worker python -m agents.orchestrator.smoke`
- Coleta de conteúdo (sem IA; fontes em `config/sources.yaml`): `docker compose -f infra/docker-compose.yml run --rm worker python -m agents.orchestrator.collect` (opções: `--since-hours 36`, `--page-limit 60`)
- Triagem e resumo com Haiku (gasta cota do Pro; lotes e limites em `config/agents.yaml`): `docker compose -f infra/docker-compose.yml run --rm worker python -m agents.orchestrator.enrich` (opção: `--only triage` ou `--only summarizer`)
- Cadastrar o dono (uma vez; e-mail e senha só na fase do login): `docker compose -f infra/docker-compose.yml run --rm worker python -m agents.orchestrator.users add --name "Seu nome"` (opções: `--timezone America/Sao_Paulo`, `--push-hour 9`; `users list` lista)
- Montar a pílula do dia (curadoria com Opus + validação + abertura com Sonnet; gasta cota): `docker compose -f infra/docker-compose.yml run --rm worker python -m agents.orchestrator.curate` (opções: `--date AAAA-MM-DD`, `--force` para refazer uma pílula pronta)
- Ler a pílula no terminal: `docker compose -f infra/docker-compose.yml run --rm worker python -m agents.orchestrator.show_digest` (opção: `--date AAAA-MM-DD`)
- App no celular (PWA via Tailscale; passo a passo em `docs/setup/instalar-no-celular.md`): o `web` publica só em `127.0.0.1:3000`; `tailscale serve --bg localhost:3000` expõe em HTTPS só na rede Tailscale. Nunca usar `tailscale funnel`.
- Agendamento: o `worker` roda coleta → triagem/resumo → pílula às 5h (`schedule.pipeline_hour` em `config/agents.yaml`) e recupera o dia ao subir se ainda não houver pílula. Ver: `docker compose -f infra/docker-compose.yml logs worker | Select-String "pipeline"`
- Testes E2E do app (Playwright contra uma API simulada): `docker compose -f infra/docker-compose.yml --env-file .env --profile e2e up -d e2e-stub web-e2e` e depois `docker compose -f infra/docker-compose.yml --env-file .env --profile e2e run --rm e2e`
- Ofensiva (API interna; as telas vêm na próxima fatia): `docker compose -f infra/docker-compose.yml exec api python -c "import urllib.request;print(urllib.request.urlopen('http://localhost:8000/study/streak').read().decode())"` (também `/study/sessions/open` e `/study/history?days=90`; gravação: `POST /study/sessions/start`, `POST /study/sessions/{id}/finish`, `PATCH /study/sessions/{id}`). O worker fecha os dias às 00:05 no fuso do usuário e ao subir.
- Pílula pela API (rede interna, sem login nesta fase): `docker compose -f infra/docker-compose.yml exec api python -c "import urllib.request;print(urllib.request.urlopen('http://localhost:8000/digests/today').read().decode())"`
- Resultado da triagem: `docker compose -f infra/docker-compose.yml exec db psql -U dailyai -d dailyai -c "select topic, level, count(*), round(avg(score)::numeric,1) as nota from content_items where relevant group by 1, 2 order by 1, 2"`
- Itens coletados por fonte: `docker compose -f infra/docker-compose.yml exec db psql -U dailyai -d dailyai -c "select s.name, count(*), round(avg(c.minutes),1) as media_min from content_items c join sources s on s.id = c.source_id group by s.name order by s.name"`
- Consumo registrado: `docker compose -f infra/docker-compose.yml exec db psql -U dailyai -d dailyai -c "select * from agent_runs order by id desc limit 5"`
- Testes (usam o banco `dailyai_test`, criado automaticamente; não incluem `live` nem `network`): `docker compose -f infra/docker-compose.yml --env-file .env run --rm --build tests`
- Testes `live` (chamada real ao Claude, gasta cota): `docker compose -f infra/docker-compose.yml --env-file .env run --rm tests pytest -m live -p no:cacheprovider`
- Testes `network` (acessam os sites reais de uma fonte de cada tipo): `docker compose -f infra/docker-compose.yml --env-file .env run --rm tests pytest -m network -p no:cacheprovider`
- Conferir canais do YouTube antes de cadastrar (2 unidades de cota cada; mostra ID, último upload e título): `docker compose -f infra/docker-compose.yml run --rm --no-deps mcp-youtube python -m youtube_server.resolve @GOTO- @InfoQ`
- Lint e tipos: `docker compose -f infra/docker-compose.yml --env-file .env run --rm tests sh -c "ruff check . && ruff format --check . && mypy apps agents mcp-servers/feeds/feeds_server mcp-servers/youtube/youtube_server mcp-servers/linkedin-search/linkedin_server tests"`
- Nova migração: criar o arquivo em `apps/api/migrations/versions/`; ela é aplicada no próximo `up`
- Derrubar: `docker compose -f infra/docker-compose.yml down`
- Pre-commit (uma vez): `python -m pip install --user pre-commit==4.7.0` e `python -m pre_commit install`. Use sempre `python -m pre_commit ...`, porque a pasta Scripts do Python não está no PATH.
