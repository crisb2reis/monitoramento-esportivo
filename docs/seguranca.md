# Segurança

## Como os dados são protegidos

| O que | Proteção |
| --- | --- |
| Entrada | Pela conta Google. O painel guarda o identificador e o e-mail dela |
| Senha antiga | Guardada com Argon2id até a conta ser ligada ao Google, e então apagada |
| Cliente do Google | O segredo fica só no `.env` e só o backend o recebe |
| Sessão | Cookie que scripts da página não leem. O banco guarda só um resumo do token |
| Chave do Garmin no banco | Cifrada com a `CHAVE_DE_CIFRAGEM`, que fica só no `.env` |
| Backup do banco | Cifrado com a mesma `CHAVE_DE_CIFRAGEM`. Veja [backup.md](backup.md) |
| Dados de cada conta | Separados por duas barreiras. Veja [arquitetura.md](arquitetura.md#separação-das-contas) |
| Acesso da API ao banco | Usuário próprio, sem poder de administrador, que só vê dados depois de identificar a conta |
| Cobrança | O token do Mercado Pago fica só no `.env` e só o backend o recebe. Cada aviso tem a assinatura conferida, e a situação do pagamento vem sempre da API dele |
| Ações vindas de outro site | Recusadas pela origem do pedido |
| Registros | Não trazem senha, token, chave, código do Google nem os valores gravados no banco |
| Backend | Só o Next.js fala com ele. Nenhum outro site recebe permissão de leitura |

## Criar a CHAVE_DE_CIFRAGEM

Ela é necessária para conectar o Garmin e para o backup. Não é a chave do Garmin: é criada no seu computador. Os passos são os mesmos no Windows, no Mac e no Linux.

1. Abra o terminal na pasta do projeto, onde fica o `docker-compose.yml`, e rode:

   ```bash
   docker compose run --rm --no-deps backend python -m app.cofre
   ```

2. Copie a linha inteira que aparecer, `CHAVE_DE_CIFRAGEM=...`, para o arquivo `.env` dessa pasta, no lugar da linha `CHAVE_DE_CIFRAGEM=` vazia. Se o `.env` não existir, crie-o como uma cópia do `.env.example`.
3. Rode `docker compose up -d`. O `docker compose restart` não lê o `.env` de novo.

Se você já teve uma chave de cifragem, coloque a mesma de volta em vez de criar outra. Sem ela, nenhum backup antigo abre, e a chave do Garmin precisa ser cadastrada de novo. Guarde uma cópia fora do computador e longe do backup do banco: quem tiver os dois consegue ler a chave do Garmin.

## Entrada com o Google

- O painel usa OpenID Connect com código de autorização. O segredo do cliente e os tokens ficam no backend e nunca chegam ao navegador.
- `state`, `nonce` e PKCE saem de um segredo novo a cada entrada, guardado por 10 minutos em um cookie que scripts da página não leem. Sem ele, a volta do Google é recusada. Isso impede que um link pronto faça você entrar na conta de outra pessoa.
- O backend confere emissor, destinatário, validade e `nonce` do token. A assinatura não é conferida, porque o token vem direto do Google por HTTPS, [caso em que o Google dispensa a conferência](https://developers.google.com/identity/openid-connect/openid-connect).
- A conta é reconhecida pelo `sub`, nunca pelo e-mail.
- Uma conta Google nunca assume sozinha uma conta que já existe: antes é preciso entrar com a senha dela.
- O cadastro é aberto: uma conta Google nova cria a própria conta, com 7 dias de teste. Ele só fica fechado enquanto a única conta do painel ainda usa senha.
- Falta limitar as tentativas e os cadastros por endereço de rede, o que depende do proxy da hospedagem.

## Administração

- O administrador é a primeira conta do painel. A API não consegue dar esse papel a outra depois: o banco recusa.
- Cada rota de `/api/admin` confere o papel no backend. Para os outros, a tela Clientes responde que não existe.
- Essas rotas trabalham sem identificar a conta do cliente, então o banco não as deixa ler treinos, sono nem a chave do Garmin.
- Uma conta suspensa perde as sessões na hora, não entra de novo e deixa de sincronizar. A do administrador não pode ser suspensa.
- Com o plano vencido, cancelado ou pendente, o backend recusa as rotas de dados com o código 402, e a pessoa só alcança a assinatura, a conexão com o Garmin, o perfil e a exportação e exclusão dos próprios dados. A sincronização dela continua. Uma conta sem plano não é bloqueada: para isso, use a suspensão.

## Contas que ainda usam senha

São as criadas antes da entrada com o Google e as que passaram pelo `app.redefinir_senha`. A senha é apagada quando a conta é ligada. Até lá, 10 senhas erradas bloqueiam o usuário digitado por até 15 minutos, exista ele ou não, sem atrapalhar os outros. Há também um limite de 100 tentativas erradas no painel todo, no mesmo período. Alguém de fora pode provocar os dois, mas quem já entrou continua usando. O limite do painel todo não tem comando para desfazer: espere até 15 minutos sem novas tentativas. Para desfazer o de uma conta na hora, rode `docker compose exec backend python -m app.redefinir_senha`, com o nome dela no fim se houver mais de uma.

Um backup feito antes de ligar a conta ainda tem o resumo da senha antiga. Se ele for restaurado, a senha volta a valer até você ligar a conta de novo.

## Publicar fora do seu computador

- Use um proxy com HTTPS na frente do frontend. Ele precisa enviar `X-Forwarded-Proto` e manter o `Host` original. Deve também substituir `X-Forwarded-Proto` e `X-Forwarded-Host` quando vierem de fora.
- Confira se o proxy não troca o `Host` por `localhost`, como o nginx faz por padrão. Nesse caso, o painel não percebe que está fora do seu computador e aceita HTTP.
- Por HTTP, o painel só abre em `localhost`. Em outro endereço, ele responde que precisa de HTTPS.
- Troque o `ENDERECO_DO_PAINEL` e cadastre o novo endereço de retorno no cliente do Google. Veja [google.md](google.md).
- Não publique as portas do backend nem do banco.
- Troque a `POSTGRES_PASSWORD` antes de criar o banco e preencha a `POSTGRES_PASSWORD_API` com outra senha. Se as duas forem iguais, quem descobrir a da API também entra como administrador.

## Verificações automáticas

O fluxo [seguranca.yml](../.github/workflows/seguranca.yml) roda em cada pull request e uma vez por semana. Ele procura segredos em todo o histórico e falhas conhecidas nas dependências. O GitHub também recusa o envio de segredos que ele reconhece.

O repositório é público. Nunca envie chave, exportação do Garmin ou dado pessoal, nem em testes, imagens ou issues.
