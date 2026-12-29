# Arquitetura

```mermaid
flowchart LR
  N[Navegador] --> F[Frontend: Next.js]
  F --> B[Backend: FastAPI]
  B --> P[(PostgreSQL)]
  S[Sincronização em segundo plano] --> P
  S --> G[API Personal do Garmin]
```

## Quem faz o quê

| Parte | Responsabilidade | Não faz |
| --- | --- | --- |
| Frontend | Monta as telas no servidor e formata números e datas | Não chama o Garmin, não acessa o banco e não calcula indicadores |
| Backend | API do painel, cálculos e acesso ao banco | Não chama o Garmin durante o pedido de uma tela. A exceção é testar a chave ao cadastrá-la |
| Banco | Guarda os dados em unidades padrão | |
| Garmin (`backend/app/garmin/`) | Único lugar que conhece a API do Garmin | Não é carregado pelas telas |

## Regras

- **O navegador fala só com o Next.js.** O Next.js consulta o backend pela rede interna, então o backend não precisa ficar exposto.
- **As telas leem somente o PostgreSQL.** Assim, continuam funcionando com o Garmin fora do ar.
- **A sincronização roda em um processo próprio.** É o `app.garmin.sincronizar`, com a mesma imagem do backend e outro comando. O botão das telas só deixa um pedido no banco, que esse processo atende em segundos.
- **O esquema muda só por migração**, em `backend/migracoes/`. O backend aplica as migrações pendentes ao iniciar.
- **O contrato vem do backend.** `npm run tipos:gerar` grava `frontend/openapi.json` e `frontend/lib/contrato.ts`. Um teste do backend falha se o contrato salvo estiver desatualizado.
- **Dados fictícios têm origem marcada** na coluna `origem`, e as telas mostram o aviso "Dados fictícios". Eles entram ao criar a conta e nunca são gravados em uma que já tenha dados reais.

## Tabelas

| Conteúdo | Onde fica |
| --- | --- |
| Contas e sessões do painel | `usuario`, `sessoes` |
| Conexão com o Garmin, com a chave só cifrada | `conexao_garmin` (`backend/app/chave.py`) |
| Execuções de sincronização | `sincronizacoes`, e em `progresso_da_sincronizacao` os dias já buscados de cada tipo |
| Um registro por dia | `noites`, `hrv`, `resumos_diarios` |
| Atividades, com o tempo em cada zona na coluna `zonas_s` | `atividades` |
| Voltas e melhores trechos de cada atividade | `voltas`, `melhores_marcas` |
| Indicadores do mês | `meses` |
| Cadastros da pessoa | `provas`, `metas`, `treinos_planejados` |

- **Tudo tem dona.** Toda tabela com dados da pessoa tem `usuario_id` e sai junto com a conta.
- **Gravar de novo atualiza.** Dados importados passam por `backend/app/gravacao.py`, que nunca cria duplicata.
- **Nulo é sem dado; zero é zero.**
- **Origem de cada valor:** a coluna `origem` diz de onde a linha veio, e `calculados` lista as colunas que o painel calculou. As demais foram recebidas do Garmin. As voltas têm a mesma origem da atividade, e todo o conteúdo de `melhores_marcas` é calculado.

## Separação das contas

O banco já separa os dados de várias contas, mas o painel ainda só deixa criar a primeira. O restante do caminho está na [issue #58](https://github.com/crisb2reis/monitoramento-esportivo/issues/58).

Depois de conferir a sessão, `identificar` (`backend/app/banco.py`) diz ao banco de quem é o pedido. A partir daí valem duas barreiras. Os testes desligam uma de cada vez e conferem que a outra segura as telas:

1. **Filtro automático.** Toda consulta do SQLAlchemy a uma tabela `PorConta` recebe o filtro da conta. Ninguém precisa lembrar de escrevê-lo. Não cobre SQL escrito à mão, consultas a `Tabela.__table__`, inserções, nem as tabelas `usuario` e `sessoes`.
2. **Regra no PostgreSQL (RLS).** Cada transação troca para o papel `painel_conta`, que só enxerga e grava as linhas da conta. Vale também para SQL escrito à mão. O papel é criado pela migração e não tem senha nem entrada própria.

- **Sem conta identificada**, só o filtro automático vale: as consultas do SQLAlchemy às tabelas `PorConta` voltam vazias, e gravar sem dizer a conta falha. SQL escrito à mão ainda alcança o banco inteiro, então chame `identificar` antes de tudo.
- **Quem trabalha sem conta identificada:** a criação da conta, a entrada, a conferência da sessão, as migrações, o backup, a lista de contas a sincronizar e os comandos de terminal `redefinir_senha`, `ficticios.carregar` e os do Garmin, até escolherem a conta.
- **Limite conhecido:** a API ainda entra no banco com o usuário `painel`, que é administrador, e só depois troca de papel. Antes de abrir o painel para outras pessoas, ela precisa de um usuário próprio, sem acesso a nada enquanto a conta não for identificada. A migração `0013` cria o papel, então quem a roda precisa poder criar papéis.
- **Tabela nova com dados da pessoa:** herde de `PorConta` e, na migração, ligue a RLS e dê acesso ao papel, como na `0013`. Um teste falha se faltar algo.
- **Sincronização:** uma conta por vez, cada uma com a própria trava. O problema de uma não para as outras.

## Datas, horários e números

- **Treino:** fica no dia do lugar onde aconteceu, mesmo em viagem. O instante do início fica em UTC, com o desvio do lugar em `desvio_utc_min`, e o dia fica em `data_local`. O banco recusa os três se não combinarem.
- **Sono:** fica na data em que a pessoa acordou. O banco recusa uma noite gravada em outro dia.
- **Semana:** vai de segunda a domingo.
- **`FUSO_HORARIO`:** diz que dia é hoje e serve para um horário que venha sem o lugar. A conversão fica só em `backend/app/datas.py`.
- **Períodos das telas:** contam a partir do último dia com dados, não do relógio.
- **Formatação:** números, unidades, durações e datas são escritos só por `frontend/lib/formato.ts`. O `npm run estilo` reprova uma unidade escrita direto na tela.
- **Estados das telas:** `comDados` (`frontend/ui/Tela.tsx`) explica como conectar o Garmin quando ainda não há dados. Uma falha na consulta principal mostra `error.tsx` com o menu; nas partes do topo e no detalhe, `tentar` esconde ou avisa só naquela parte. Dentro de `Secao`, passe uma função para que um dado inesperado só afete aquele bloco. Os links usam `Ir`, que avisa enquanto a próxima tela carrega.

## Configuração

Todas as variáveis são opcionais no uso local. O modelo está em `.env.example`.

| Variável | Usada por | Padrão |
| --- | --- | --- |
| `POSTGRES_PASSWORD` | Docker Compose | `painel-local` |
| `CHAVE_DE_CIFRAGEM` | Backend | vazia, sem poder conectar o Garmin nem fazer backup |
| `FUSO_HORARIO` | Backend | `America/Sao_Paulo` |
| `PASTA_DAS_COPIAS` | Backup, fora do Docker | `copias`, na raiz do projeto |
| `GUARDAR_COPIAS` | Backup | 14 |
| `DADOS_FICTICIOS` | Backend | `true`. Com `false`, uma conta nova começa vazia |
| `SINCRONIZAR_A_CADA_MIN` | Sincronização | 60, com mínimo de 15 |
| `DATABASE_URL` | Backend, fora do Docker | banco local na porta 5434 |
| `DATABASE_URL_TESTE` | Testes do backend | banco `painel_teste` local |
| `BACKEND_URL` | Frontend, fora do Docker | `http://localhost:8000` |
