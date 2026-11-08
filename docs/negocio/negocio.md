# DailyAI — Fase 0: Planejamento

Oct 31, 2026 · @Cesar Morales Leonardo

## Visão e problema

O DailyAI entrega, todo dia, de 30 a 60 minutos de conteúdo selecionado sobre IA e engenharia de software, pronto para consumir no celular.

O problema: a área muda toda semana, as fontes são muitas e espalhadas, e acompanhar tudo consome mais tempo do que estudar. Quem tenta se atualizar sozinho gasta tempo garimpando, perde novidades importantes ou para de acompanhar.

A proposta: um agente faz a garimpagem de madrugada, escolhe o que vale a pena, resume cada item e monta um pacote do tamanho certo. O usuário só abre o app, estuda e registra o tempo. A ofensiva transforma isso em hábito.

## Público e fases

Na primeira fase o app é de uso pessoal, com um único usuário. A IA roda na assinatura Claude Pro do dono, sem custo extra. A abertura para outras pessoas vem depois e exige trocar a autenticação da IA por uma chave de API paga.

| Fase | Usuários | IA | Custo |
| --- | --- | --- | --- |
| Pessoal (agora) | 1, o dono | Assinatura Pro via token OAuth | Zero além da assinatura |
| Multiusuário (futuro) | Várias contas | Chave de API da Anthropic | Pago por uso, com teto mensal |

Persona principal: desenvolvedor que trabalha com IA no dia a dia, estuda em paralelo e tem pouco tempo para garimpar novidades. Lê em português e em inglês e consome tanto texto quanto vídeo.

Mesmo na fase pessoal, todos os dados já são separados por conta, para que a abertura não exija refazer o banco.

## Escopo

| Dentro | Fora (por enquanto) |
| --- | --- |
| PWA instalável no celular, interface em português | App nativo em loja (Play Store / App Store) |
| Pílula diária gerada de madrugada e pronta ao abrir o app | Discord e WhatsApp |
| Fontes: web, blogs e newsletters (RSS), YouTube, LinkedIn (artigos), Hacker News, Reddit, dev.to, arXiv / Hugging Face Papers | Instagram e X (API do X é paga por uso) |
| Resumos em português, fontes em português e inglês | Tradução integral dos conteúdos |
| Registro de sessões de estudo, ofensiva, histórico e horas | Ranking ou competição entre usuários |
| Push diário às 9h | Notificações por e-mail ou SMS |
| Feedback por item (gostei / não gostei) | Comentários e compartilhamento social |
| Execução em Docker no computador do dono | Hospedagem em nuvem paga |

## A pílula diária

Cada pílula soma entre 30 e 60 minutos de consumo estimado e fica disponível no app a partir das 6h.

Temas cobertos: evolução da IA (modelos, pesquisa, lançamentos), engenharia de software, desenvolvimento de software, agentes de IA e metodologias emergentes (como Spec-Driven Development e AI First).

Regras de montagem:

1. **Tempo**: a soma das durações estimadas fica entre 30 e 60 min. Texto conta a \~230 palavras/min; vídeo conta pela duração real.
2. **Mistura de formatos**: pelo menos um vídeo e pelo menos dois textos por dia, quando houver material bom.
3. **Diversidade**: no máximo 40% do tempo num único tema e no máximo 2 itens da mesma fonte. Exceção: um item âncora por pílula (palestra ou paper de 25 a 40 min) pode passar dos 40%, desde que nenhum outro item seja do mesmo tema (ver ADR 0003).
4. **Sem repetição**: nada que já apareceu numa pílula anterior entra de novo.
5. **Idioma**: fontes em português e inglês; todo resumo e título explicativo em português.
6. **Papers**: no máximo 1 paper acadêmico por dia, por ser leitura pesada.

Cada item mostra: título, fonte, formato, tempo estimado, tema, resumo de 2 a 3 linhas e o motivo de ter sido escolhido. A pílula abre com um parágrafo curto destacando o assunto mais importante do dia.

O usuário marca cada item como lido/assistido e pode dar 👍 ou 👎. O feedback ajusta o peso dos temas e das fontes nas próximas pílulas.

## Temas e fontes

A pílula cobre cinco temas, todos centrados em como a IA está mudando o desenvolvimento de software.

| Tema | O que cobre |
| --- | --- |
| Evolução da IA | Novos modelos, lançamentos, pesquisa e tendências |
| Agentes de IA | Frameworks, MCP, sistemas multiagentes, padrões e casos reais |
| Engenharia de software | Arquitetura, qualidade, práticas de time e carreira |
| Desenvolvimento de software | Linguagens, ferramentas e o uso de IA no dia a dia do dev |
| Metodologias emergentes | Spec-Driven Development, AI First e novos fluxos de trabalho |

Todas as fontes são gratuitas:

| Fonte | Como acessar | O que traz |
| --- | --- | --- |
| LinkedIn (artigos) | Busca web restrita a linkedin.com/pulse | Artigos longos de profissionais |
| YouTube | Data API v3 (cota gratuita diária) | Vídeos de canais curados e busca por tema |
| Hacker News | API oficial gratuita | O que a comunidade técnica está discutindo |
| Reddit | RSS dos subreddits (r/ExperiencedDevs, r/LocalLLaMA, r/MachineLearning, r/softwarearchitecture) | Discussões e relatos práticos |
| dev.to | API gratuita | Artigos técnicos por tag (ai, agents, architecture) |
| Newsletters e blogs | RSS (Anthropic, OpenAI, DeepMind, GitHub Blog, Martin Fowler, InfoQ, Simon Willison, Latent Space, The Pragmatic Engineer, Thoughtworks) | Fontes primárias e análises de qualidade |
| arXiv + Hugging Face Papers | API e RSS gratuitos | Pesquisa nova, com no máximo 1 paper por dia para não pesar |
| Web em geral | Busca web do próprio Claude | Novidades que não estão nos feeds |

## Ofensiva e acompanhamento de estudos

Um dia conta para a ofensiva quando a soma das sessões de estudo do dia chega a 15 minutos. A ofensiva só zera no terceiro dia seguido sem estudo.

| Situação | Efeito na ofensiva |
| --- | --- |
| Dia com 15 min ou mais (soma das sessões) | +1 dia |
| 1º ou 2º dia seguido abaixo de 15 min | Congelada: não sobe nem zera |
| 3º dia seguido abaixo de 15 min | Zera; recorde e histórico continuam guardados |

Regras das sessões:

- O usuário toca em **Iniciar estudo** e depois em **Finalizar estudo**. A duração é a diferença entre os dois.
- Ao finalizar, escolhe os temas estudados (pré-marcados com os itens da pílula que ele abriu).
- Um dia pode ter várias sessões; elas são somadas.
- O dia é o calendário do fuso do usuário (America/Sao\_Paulo), não UTC.
- Uma sessão que atravessa a meia-noite conta no dia em que começou.
- Uma sessão esquecida aberta fecha sozinha após 4 horas, e o usuário pode corrigir a duração.

O painel mostra:

- Ofensiva atual, recorde e quantos dias faltam para perder (quando está congelada).
- Calendário de dias estudados, com intensidade por tempo.
- Horas por dia e total acumulado.
- Temas estudados por dia e no total.

## Notificações push

Um push por dia, às 9h no fuso do usuário, avisa que a pílula está pronta e muda o tom conforme o estado da ofensiva.

| Estado da ofensiva | Mensagem |
| --- | --- |
| Ativa | "Sua pílula de hoje está pronta. Ofensiva: 12 dias, bora pro 13º?" |
| 1 dia sem estudo | "Sua pílula está pronta. Faltam 2 dias para perder sua ofensiva de 12 dias." |
| 2 dias sem estudo | "Último dia para salvar sua ofensiva de 12 dias!" |
| Zerada | "Nova pílula pronta. Que tal começar uma nova ofensiva hoje?" |
| Pílula falhou | "Hoje a pílula atrasou. Sua ofensiva segue valendo com qualquer estudo." |

O horário é configurável por usuário. No iPhone, o push só funciona com o PWA instalado na tela inicial (iOS 16.4 ou superior).

## Métricas de sucesso

O produto funciona se a pílula sai todo dia e é consumida. As metas abaixo são para os primeiros 60 dias de uso pessoal.

| Métrica | Meta |
| --- | --- |
| Pílulas geradas no horário (até 6h) | 95% dos dias |
| Tempo estimado da pílula dentro de 30–60 min | 100% das pílulas |
| Dias com estudo de 15 min ou mais | 5 de cada 7 dias |
| Itens da pílula marcados como consumidos | 60% ou mais |
| Itens com 👍 entre os avaliados | 70% ou mais |
| Consumo da cota Claude Pro pelo agente | Até 40% da cota |
| Itens repetidos entre pílulas | Zero |

## Riscos e restrições

| Risco | Impacto | Mitigação |
| --- | --- | --- |
| Token da assinatura usado fora do uso individual, ou pipeline diário automatizado não entendido como "uso comum" pela Anthropic (ver ADR 0001) | Violação dos termos da Anthropic; restrição sem aviso | App fica pessoal; troca para chave de API isolada e barata (US$ 10–20/mês estimados); abrir para outros só com chave de API |
| Variável ANTHROPIC\_API\_KEY ou ANTHROPIC\_AUTH\_TOKEN presente no ambiente | Consumo passa a ser cobrado por token | O app se recusa a iniciar se qualquer uma existir |
| Cota do Pro esgotada pelo agente | Dono fica sem Claude no dia | Execução às 5h, limite de turnos, Haiku no volume, registro de consumo |
| Opus indisponível ou caro na cota do Pro | Curadoria pior ou cota esgotada | Modelo de cada etapa configurável; Sonnet como alternativa |
| Computador desligado ou sem internet | Sem pílula no dia | Push avisa o atraso; nova tentativa ao religar |
| Windows 10 sem atualizações de segurança | Máquina vulnerável | Acesso só pela rede privada (Tailscale); migrar para Ubuntu Server |
| LinkedIn só via busca web | Cobertura parcial dos artigos | Aceito; demais fontes compensam |
| Fonte muda formato ou sai do ar | Menos itens no dia | Cada fonte isolada; falha de uma não derruba a pílula |
| Vazamento de token ou chave | Uso indevido da conta | Segredos fora do código, varredura no commit, rotação |
