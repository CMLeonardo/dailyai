# ADR 0001 — Autenticação da IA com o token da assinatura Pro

- **Data:** 31/10/2026
- **Status:** aceita
- **Relaciona-se a:** decisão nº 2 do `tecnico.md` ("Uso pessoal primeiro, com a assinatura Pro")

## Contexto

O worker usa o Claude Agent SDK para triagem, resumos, busca e curadoria. Na fase pessoal, a ideia é rodar sobre a assinatura Claude Pro do dono, via `CLAUDE_CODE_OAUTH_TOKEN` (gerado por `claude setup-token`, validade de 1 ano), sem custo extra.

Na implementação da fatia 2 da Fase 1, a documentação oficial do Claude Code trouxe nuances que não estavam nos docs do projeto. Em code.claude.com/docs/en/legal-and-compliance, consultada em 31/10/2026:

> **OAuth authentication** is intended exclusively for purchasers of Claude Free, Pro, Max, Ultra, Team, and Enterprise subscription plans and is designed to support ordinary use of Claude Code and other native Anthropic applications.

> **Developers** building products or services that interact with Claude's capabilities, including those using the Agent SDK, should use API key authentication [...]. Anthropic does not permit third-party developers to offer Claude.ai login into their own applications, or to route requests through Free, Pro, Max, or Ultra plan credentials on behalf of their users.

> Advertised usage limits for Pro, Max, and Ultra plans assume ordinary, individual usage of Claude Code and the Agent SDK.

> Anthropic reserves the right to take measures to enforce these restrictions and may do so without prior notice.

## Decisão

Seguir com o token do Pro na fase pessoal. Leitura adotada: um único usuário, o dono, usando a própria assinatura para si mesmo é "uso individual". O que é explicitamente proibido é usar a credencial do plano em nome de outros usuários, e isso o app não faz nesta fase.

## Consequências

- **Risco aceito:** um pipeline diário automatizado pode não ser entendido como "uso comum". A Anthropic pode restringir sem aviso. O risco está registrado no `negocio.md`.
- **Multiusuário continua exigindo API key paga.** A documentação confirma isso.
- **Troca barata:** o modo de autenticação fica isolado em `agents/common/auth.py` e `agents/common/secrets.py`. Migrar para API key significa trocar a trava (que hoje recusa `ANTHROPIC_API_KEY`), ler a chave de um Docker secret e atualizar esta ADR e o `CLAUDE.md`, sem mexer no pipeline.
- **Estimativa para a alternativa:** com API key, o volume previsto no `tecnico.md` custaria na ordem de US$ 10 a 20 por mês. É uma estimativa ainda não medida; o custo real por execução fica em `agent_runs.cost_usd`.
- **Trava estendida:** o worker recusa iniciar com `ANTHROPIC_API_KEY` **ou** `ANTHROPIC_AUTH_TOKEN`. Pela precedência do Claude Code, os dois têm prioridade sobre `CLAUDE_CODE_OAUTH_TOKEN` e trocariam a cobrança.
- **Revisar esta decisão** se a Anthropic publicar uma regra mais específica, se o uso da cota passar da meta de 40% ou antes de abrir o app para outras pessoas.
