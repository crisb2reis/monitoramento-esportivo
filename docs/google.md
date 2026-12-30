# Entrar com o Google

O painel usa a sua conta Google no lugar de um usuário e uma senha próprios. Para isso, cada instalação precisa de um cliente OAuth, criado por você no Google Cloud.

## Criar o cliente

1. Abra o [Google Auth Platform](https://console.cloud.google.com/auth/overview) e crie ou escolha um projeto.
2. Clique em **Get started** e preencha o nome do app e o e-mail de contato. Em **Audience**, escolha **External**.
3. Em **Clients**, crie um cliente do tipo **Web application**.
4. Em **Authorized redirect URIs**, coloque exatamente:

   ```
   http://localhost:3003/entrar/google/retorno
   ```

5. Copie o ID e o segredo do cliente. O segredo aparece uma única vez.

Se o cliente já existe, basta conferir se ele é do tipo Web e se tem esse endereço de retorno.

## Configurar o painel

No `.env`, que não vai para o GitHub, preencha:

```bash
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
```

Depois rode `docker compose up -d`. Não coloque esses valores em nenhum outro arquivo, nem em issues ou imagens. O arquivo JSON que o Google oferece para baixar também tem o segredo: guarde-o fora da pasta do projeto.

Abra o painel sempre pelo endereço configurado, `http://localhost:3003`. Por `127.0.0.1`, a volta do Google cai em outro endereço, e a entrada não é concluída.

Fora do seu computador, troque `ENDERECO_DO_PAINEL` pelo endereço com HTTPS, sem barra no fim, e cadastre no cliente o endereço de retorno correspondente. O Google só aceita HTTP em `localhost`.

## Primeira entrada

- **Painel novo:** a primeira conta Google que entrar é a do administrador. Entre logo depois de instalar. As próximas criam contas de cliente, com 7 dias grátis.
- **Painel que já tinha usuário e senha:** entre com eles uma última vez e escolha a conta Google. Seus dados continuam, e ela é a do administrador. Até lá, contas novas são recusadas. O usuário, a senha e as sessões antigas são apagados. Enquanto o cliente não estiver no `.env`, a senha continua abrindo o painel.

## Perdi o acesso à conta Google ou quero trocar

No computador do painel, rode:

```bash
docker compose exec backend python -m app.redefinir_senha
```

Com mais de uma conta, o comando lista todas, com o e-mail e qual é a do administrador. Rode de novo com o nome dela no fim, como `conta-1`. **Confira antes:** a senha provisória abre os dados daquela conta.

O comando desliga a conta Google, encerra as sessões, pede uma senha provisória e mostra o usuário. Na página de entrada, use primeiro **Recebeu uma senha provisória?** e só depois ligue a nova conta Google. Os dados não mudam.

Se você clicar antes em **Entrar com o Google**, nasce uma conta nova com ela, e o painel recusa a ligação. Nesse caso, clique em **Agora não** e em **Sair**, entre nessa conta nova pelo Google, apague-a em **Garmin**, "Apagar tudo e recomeçar", e volte a entrar com a senha.

## O que o painel recebe e guarda

O painel pede `openid email`, o mínimo que o Google aceita. Ele guarda o `sub`, o número que identifica a sua conta Google, e o e-mail confirmado, que serve só para o administrador reconhecer a conta. Os tokens são descartados. O Google fica sabendo que você entrou neste app, mas não recebe nenhum dado de treino ou de saúde.

## O que diz o Google

Conferido em 29/12/2026:

- Com esses escopos, um app em modo de teste não exige lista de usuários de teste, não mostra o aviso de app não verificado e a autorização não vence em 7 dias ([público do app](https://support.google.com/cloud/answer/15549945?hl=en)).
- Mostrar o nome e o logotipo do app na tela do Google pode exigir a verificação da marca.
- O `sub` nunca muda nem é reaproveitado. O e-mail não deve ser usado para identificar a pessoa ([OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect)).
- As páginas consultadas não citam cobrança pelo login, mas também não afirmam que ele é gratuito.
