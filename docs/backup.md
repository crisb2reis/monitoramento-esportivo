# Backup e registros

## O que é guardado

O serviço `copia` grava um arquivo por dia em `copias/`, como `painel-2026-12-29.copia`, e mantém os 14 mais recentes. Mude a quantidade com `GUARDAR_COPIAS` no `.env`. Enquanto o painel só tiver contas novas, em teste e com dados fictícios, nenhuma cópia é feita, para não ocupar o lugar das boas.

- **Entra tudo:** conta, planilha de treino, provas, metas, tipos de treino corrigidos por você, dados importados, progresso da sincronização e a chave do Garmin, que já fica cifrada no banco.
- **Fica de fora:** sessões abertas e tentativas de entrada. Depois de restaurar, entre de novo com a mesma conta Google. Uma cópia feita antes de ligar a conta ao Google ainda pede o usuário e a senha daquela época.
- **Cifragem:** cada arquivo só abre com a `CHAVE_DE_CIFRAGEM` do `.env`. Sem ela no `.env`, nenhuma cópia é feita, e o motivo aparece em `docker compose logs copia`.

A pasta fica no mesmo computador que o banco. Copie os arquivos de vez em quando para outro lugar, e guarde a `CHAVE_DE_CIFRAGEM` separada deles.

Para fazer uma cópia na hora:

```bash
docker compose run --rm copia python -m app.copia agora
```

Ela leva a hora no nome, não troca a cópia do dia e só sai da pasta se você a apagar.

## Restaurar

A restauração só funciona em um banco sem dados seus, para nunca apagar nada por engano. Um painel recém-instalado serve, se você ainda não criou a conta nele.

1. Em um computador novo, baixe o projeto e coloque no `.env` a mesma `CHAVE_DE_CIFRAGEM` de quando a cópia foi feita. Preencha também o cliente do Google, como em [google.md](google.md).
2. Coloque o arquivo na pasta `copias`.
3. Suba só o banco e restaure:

```bash
docker compose up -d --wait banco
docker compose run --rm --no-deps copia python -m app.copia restaurar /copias/painel-2026-12-29.copia
docker compose up -d --build
```

Se este computador já tiver um painel com dados seus, faça uma cópia na hora, guarde-a em outro lugar e só então apague o banco com `docker compose down --volumes`. **Esse comando apaga todos os dados do painel.** Depois, siga do passo 2.

Uma cópia feita por uma versão mais antiga do painel é atualizada sozinha. Uma feita por versão mais nova pede que você atualize o código.

## Falhas e registros

- **Garmin fora do ar:** o painel continua com os dados salvos. Cada consulta tem tempo máximo de 30 segundos e é repetida depois de 2 e de 8 segundos.
- **Falha no meio da sincronização:** cada bloco é gravado inteiro ou não é gravado.
- **Saúde do painel:** `http://localhost:8003/saude` responde se o backend e o banco estão no ar. O Docker usa o mesmo endereço.
- **Registros:** `docker compose logs sincronizacao` e `docker compose logs copia` mostram uma linha de JSON por evento. As linhas de uma mesma sincronização têm o mesmo número em `execucao`. Nenhuma traz chave, senha ou dados de saúde.
