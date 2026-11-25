# Instalar o DailyAI no celular (Android)

O app roda no seu PC, dentro do Docker. O celular acessa por uma rede privada do **Tailscale**, com HTTPS, que é o que permite instalar o PWA. Só os aparelhos da sua conta Tailscale enxergam o app: nada fica exposto na internet nem na rede Wi-Fi local.

Faça isso uma vez só. Depois, a pílula aparece todo dia às 5h, sem você rodar nada.

## 1. Subir o app no PC

No PowerShell, na raiz do repositório:

```powershell
docker compose -f infra/docker-compose.yml --env-file .env up -d --build
```

Confira no navegador do PC: **http://localhost:3000** deve mostrar a pílula de hoje, ou a mensagem "A pílula de hoje ainda não está pronta".

## 2. Criar a conta e instalar o Tailscale no PC

1. Acesse **https://tailscale.com** e clique em **Get started**. O plano pessoal é gratuito. Entre com Google, Microsoft ou GitHub.
2. Baixe e instale o **Tailscale para Windows**.
3. Clique no ícone do Tailscale, perto do relógio, e escolha **Log in**, usando a mesma conta do passo 1.

## 3. Ativar o HTTPS na sua rede Tailscale

No painel **https://login.tailscale.com/admin/dns**:

1. Confira que **MagicDNS** está ativado. Em contas novas, ele já vem ligado.
2. Em **HTTPS Certificates**, clique em **Enable HTTPS**.

## 4. Publicar o app na rede Tailscale

No PowerShell do PC:

```powershell
tailscale serve --bg localhost:3000
tailscale serve status
```

O `status` mostra o endereço do app, no formato **https://\<nome-do-pc\>.\<sua-rede\>.ts.net**. Anote esse endereço.

- O `--bg` deixa o app publicado de forma permanente, mesmo depois de reiniciar o PC.
- **Nunca use `tailscale funnel`**: ele publica na internet aberta.
- Para tirar o app do ar: `tailscale serve --https=443 localhost:3000 off`.

## 5. Instalar o Tailscale no Android

1. Na **Play Store**, instale o **Tailscale**.
2. Abra o app e entre com a **mesma conta** do PC.
3. Ative a conexão. O Android vai pedir permissão de VPN; aceite.

## 6. Instalar o DailyAI no Android

1. Com o Tailscale conectado, abra o **Chrome** no celular.
2. Acesse o endereço do passo 4 (`https://<nome-do-pc>.<sua-rede>.ts.net`).
   - O primeiro acesso pode levar alguns segundos, enquanto o certificado HTTPS é emitido.
3. Toque no menu **⋮** e escolha **Instalar app**. Em algumas versões, a opção se chama **Adicionar à tela inicial** e depois **Instalar**.
4. O ícone do DailyAI aparece na tela inicial. Ele abre em tela cheia, como um app.

Depois de abrir uma vez, a **última pílula fica disponível mesmo sem internet**.

## 7. Para a pílula sair todo dia

- **Às 5h**, o worker roda sozinho a coleta, a triagem e os resumos e monta a pílula.
- **Se o PC estiver desligado às 5h**, a pílula é gerada assim que o PC ligar e o Docker subir.
- No Docker Desktop: **Settings → General → Start Docker Desktop when you sign in to your computer**.
- O celular precisa do Tailscale **conectado** para abrir uma pílula nova. A última pílula abre offline.

## Conferir se está tudo certo

```powershell
# Serviços no ar (web, api, worker e MCPs healthy; migrate Exited 0)
docker compose -f infra/docker-compose.yml ps -a

# Próxima execução agendada e últimas execuções do pipeline
docker compose -f infra/docker-compose.yml logs worker | Select-String "next daily pipeline|pipeline"

# Pílula de hoje no terminal
docker compose -f infra/docker-compose.yml run --rm worker python -m agents.orchestrator.show_digest
```

## Problemas comuns

| Sintoma | O que fazer |
| --- | --- |
| O celular não abre o endereço | Confira se o Tailscale está **conectado** no celular e no PC, e se `tailscale serve status` mostra o endereço. |
| "Instalar app" não aparece | Use o endereço **https://…ts.net**, não `http://`, nem o IP. Recarregue a página uma vez. |
| A página diz que a pílula não está pronta | O PC estava desligado ou o pipeline ainda está rodando. Veja os logs do worker. |
| A página diz que não foi possível carregar | A API pode estar parada: rode `docker compose -f infra/docker-compose.yml ps -a`. |
