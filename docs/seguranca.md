# Segurança

## Como os dados são protegidos

| O que | Proteção |
| --- | --- |
| Senha do painel | Guardada com Argon2id |
| Sessão | Cookie que scripts da página não leem. O banco guarda só um resumo do token |
| Chave do Garmin no banco | Cifrada com a `CHAVE_DE_CIFRAGEM`, que fica só no `.env` |
| Backup do banco | Cifrado com a mesma `CHAVE_DE_CIFRAGEM`. Veja [backup.md](backup.md) |
| Dados de cada conta | Separados por duas barreiras. Veja [arquitetura.md](arquitetura.md#separação-das-contas) |
| Acesso da API ao banco | Usuário próprio, sem poder de administrador, que só vê dados depois de identificar a conta |
| Entrada | Bloqueio da conta por até 15 minutos depois de 10 senhas erradas |
| Ações vindas de outro site | Recusadas pela origem do pedido |
| Registros | Não trazem senha, token, chave nem os valores gravados no banco |
| Backend | Só o Next.js fala com ele. Nenhum outro site recebe permissão de leitura |

O bloqueio vale para o usuário digitado, exista ele ou não, e não atrapalha as outras contas. Há também um limite de 100 tentativas erradas no painel todo, no mesmo período. Alguém de fora pode provocar os dois, mas quem já entrou continua usando. O limite do painel todo não tem comando para desfazer: espere até 15 minutos sem novas tentativas. Falta limitar por endereço de rede, o que depende do proxy da hospedagem. Para desfazer o de uma conta na hora, rode `docker compose exec backend python -m app.redefinir_senha`. O comando também troca a senha e encerra todas as sessões da conta.

## Chave de cifragem

```bash
docker compose run --rm --no-deps backend python -m app.cofre
```

Copie a linha que aparecer para o `.env`. Guarde uma cópia em um lugar separado do backup do banco: quem tiver os dois consegue ler a chave do Garmin. Se você perder a chave de cifragem, nenhum backup pode ser aberto, e a chave do Garmin precisa ser cadastrada de novo.

## Publicar fora do seu computador

- Use um proxy com HTTPS na frente do frontend. Ele precisa enviar `X-Forwarded-Proto` e manter o `Host` original. Deve também substituir `X-Forwarded-Proto` e `X-Forwarded-Host` quando vierem de fora.
- Confira se o proxy não troca o `Host` por `localhost`, como o nginx faz por padrão. Nesse caso, o painel não percebe que está fora do seu computador e aceita HTTP.
- Por HTTP, o painel só abre em `localhost`. Em outro endereço, ele responde que precisa de HTTPS.
- Não publique as portas do backend nem do banco.
- Troque a `POSTGRES_PASSWORD` antes de criar o banco e preencha a `POSTGRES_PASSWORD_API` com outra senha. Se as duas forem iguais, quem descobrir a da API também entra como administrador.

## Verificações automáticas

O fluxo [seguranca.yml](../.github/workflows/seguranca.yml) roda em cada pull request e uma vez por semana. Ele procura segredos em todo o histórico e falhas conhecidas nas dependências. O GitHub também recusa o envio de segredos que ele reconhece.

O repositório é público. Nunca envie chave, exportação do Garmin ou dado pessoal, nem em testes, imagens ou issues.
