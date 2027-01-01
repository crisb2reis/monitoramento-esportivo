# Monitoramento esportivo

Painel para acompanhar sono, recuperação e treinos de corrida e pedal registrados em um relógio Garmin.

**Stack:** FastAPI no backend, Next.js no frontend e PostgreSQL no banco. As decisões e as variáveis de ambiente estão em [docs/arquitetura.md](docs/arquitetura.md).

## Estado atual

A primeira versão tem nove telas: Hoje, Treino, Evolução, Atividades, Calendário, Planilha, Metas, Comparar e Recordes. Elas começam com dados fictícios, que dão lugar aos seus quando você conecta o Garmin. A planilha de treino, as provas e as metas são cadastradas por você.

A planilha pode ser importada de um arquivo `.xlsx` ou `.csv`, com um treino por linha, ou criada na própria tela, que também oferece um modelo para baixar.

Para ver um treino sem conectar o Garmin, abra **Atividades** e envie o arquivo `.fit`, ou o `.zip` que o Garmin Connect entrega em "Exportar original".

Quem abre o painel sem entrar vê uma página de apresentação com a entrada pelo Google. Os números dela são inventados: nenhum dado da conta aparece ali.

O painel segue o tema claro ou escuro do seu aparelho. Para fixar um deles, use a escolha de tema no topo das telas. Quem informa o sexo feminino em **Garmin**, na seção **Seu perfil**, vê o painel em tons de rosa.

## Clientes e administração

Quem instala o painel é o administrador e tem o botão **Clientes** no topo. Ali ele busca as contas, vê o plano e a última entrada de cada uma, muda o plano e o prazo e suspende ou reativa o acesso. Os treinos e os dados de saúde dos clientes não aparecem.

Qualquer conta Google nova cria a própria conta e começa 7 dias grátis. Com o plano vencido, cancelado ou pendente, as telas de dados fecham e a pessoa vai para **Assinatura**, onde pode renovar. Os dados continuam guardados, e ela ainda pode baixá-los ou apagá-los em **Garmin**. Com a cobrança desligada, só o administrador muda o prazo. A conta dele e as contas sem plano não são bloqueadas.

## Uso dos dados do Garmin

O painel aceita várias contas, cada uma só com os próprios dados. A chave Personal do Garmin, porém, é só para uso da própria pessoa: o que falta para atender o público está na [#58](https://github.com/crisb2reis/monitoramento-esportivo/issues/58). O projeto não é um produto da Garmin nem tem o apoio dela. O que é guardado, como exportar e como apagar está em [docs/privacidade.md](docs/privacidade.md).

## Como rodar

Com o [Docker](https://docs.docker.com/get-started/get-docker/) instalado:

```bash
git clone https://github.com/crisb2reis/monitoramento-esportivo.git
cd monitoramento-esportivo
cp .env.example .env
```

Crie um cliente de login no Google e preencha `GOOGLE_CLIENT_ID` e `GOOGLE_CLIENT_SECRET` no `.env`, como explica [docs/google.md](docs/google.md). Depois:

```bash
docker compose up --build
```

Abra http://localhost:3003. O comando cria o banco e sobe o backend e o frontend. Os dados fictícios entram quando você cria a conta. A documentação da API fica em http://localhost:8003/docs.

### Primeiro acesso

Na primeira vez, clique em **Entrar com o Google**. A primeira pessoa que entrar é a administradora, então entre logo depois de instalar. A entrada vale por 30 dias.

Se você já usava o painel com usuário e senha, entre com eles uma última vez para ligar a sua conta Google. Seus dados continuam, e a senha é apagada.

Se perder o acesso à conta Google, rode o comando abaixo no computador do painel. Ele cria uma senha provisória para ligar outra conta, encerra todas as sessões e mantém os dados.

```bash
docker compose exec backend python -m app.redefinir_senha
```

O painel só responde no seu próprio computador. Antes de publicar na internet, leia [Segurança](docs/seguranca.md).

## Como desenvolver

É preciso ter o [uv](https://docs.astral.sh/uv/) e o [Node.js](https://nodejs.org) 22.18 ou mais novo.

```bash
docker compose up -d banco

cd backend
uv run alembic upgrade head
uv run uvicorn app.main:app --reload

# em outro terminal
cd frontend
npm install
npm run dev
```

O painel abre em http://localhost:3003, a mesma porta do Docker, porque é para lá que o Google devolve você. Preencha antes o cliente do Google no `.env`, como em [docs/google.md](docs/google.md).

| Pasta | O que tem |
| --- | --- |
| `backend/app/calculos.py` | Fórmulas usadas por todas as telas, explicadas em [docs/calculos.md](docs/calculos.md) |
| `backend/app/rotas.py` | API do painel |
| `backend/app/google.py` | Entrada com a conta Google e criação das contas |
| `backend/app/clientes.py` | Painel administrativo: planos, suspensão e histórico |
| `backend/app/conta.py` | Sessões, saída e a senha das contas ainda não ligadas ao Google |
| `backend/app/modelos.py` e `backend/migracoes/` | Tabelas e migrações do banco |
| `backend/app/gravacao.py` | Gravação de dados importados, sem duplicar |
| `backend/app/pagamentos.py` e `backend/app/mercado_pago.py` | Assinaturas pagas por Pix ou cartão, explicadas em [docs/pagamentos.md](docs/pagamentos.md) |
| `backend/app/planilha.py` e `backend/app/arquivo_de_treinos.py` | Planilha de treino e leitura do arquivo importado |
| `backend/app/ficticios/` | Dados fictícios |
| `backend/app/chave.py` | Cadastro da chave do Garmin e aviso de vencimento |
| `backend/app/envio.py` | Treinos enviados em arquivo .FIT |
| `backend/app/garmin/` | Acesso ao Garmin, desligado sem chave |
| `frontend/app/(telas)/` | Uma pasta por tela do menu |
| `frontend/app/entrar/` | Página de apresentação com a entrada |
| `frontend/ui/` e `frontend/lib/` | Componentes, gráficos e formatação |

Se mudar a API, rode `npm run tipos:gerar` no frontend para atualizar o contrato.

Para parar, use `docker compose down`. Para apagar também o banco, use `docker compose down -v`.

### Testes

Cada pull request roda tudo isto sozinho no GitHub ([testes.yml](.github/workflows/testes.yml)) e fica reprovado se algo falhar. Para rodar no seu computador, com o banco ligado:

```bash
# só na primeira vez
docker compose exec banco createdb -U painel painel_teste
docker compose exec banco createdb -U painel painel_telas

# fórmulas, API, estilo e cobertura
cd backend
uv run pytest --cov
uv run ruff check . && uv run ruff format --check .

# em outro terminal: tipos, estilo e funções do frontend
cd frontend
npm install
npm run tipos && npm run estilo && npm test

# as telas no navegador; precisa do Google Chrome instalado
npm run test:telas
# o mesmo no Firefox e no motor do Safari; instale antes com: npx playwright install firefox webkit
NAVEGADOR=firefox npm run test:telas
NAVEGADOR=webkit npm run test:telas
```

Os testes usam só dados fictícios, sem chave do Garmin, sem cliente do Google e sem acesso às APIs reais. Eles rodam em bancos próprios, `painel_teste` e `painel_telas`, que são recriados a cada execução. O seu painel não é alterado.

Se você mudou a senha do banco no `.env`, informe os endereços em `DATABASE_URL_TESTE` e `DATABASE_URL_TELAS`. Ao mudar a API, rode `npm run tipos:gerar` no frontend e versione o resultado.

## Garmin

A integração fica desligada até você cadastrar a sua chave:

1. Crie a chave de cifragem com `docker compose run --rm --no-deps backend python -m app.cofre`, copie a linha para o `.env` e rode `docker compose up -d`. Se o `.env` ainda não existir, copie o `.env.example`.
2. No painel, clique em **Garmin** e siga os passos. A chave do Garmin é testada, guardada cifrada no banco e nunca mais aparece.

Se o seu `.env` ainda tiver a linha `GARMIN_PERSONAL_API_KEY`, apague-a: ela não é mais usada.

O painel avisa em todas as telas 30 dias antes do vencimento e destaca o aviso nos últimos 7. Na mesma tela você troca a chave sem perder o histórico, ou desconecta e escolhe se mantém ou apaga os dados importados.

Para ver quais dados o Garmin entrega para a sua conta, rode `docker compose exec backend python -m app.garmin.campos` com o painel no ar. A lista não traz nenhum valor, então pode ser compartilhada.

Para guardar os últimos 28 dias em `backend/dados-garmin/`, rode `uv run python -m app.garmin.baixar` na pasta `backend`. Com `--testar`, ele só confere a conexão. Essa pasta não é apagada pelo painel: se não precisar mais dela, apague à mão.

Depois de cadastrar a chave, a sincronização começa sozinha. A primeira traz até 12 meses e leva alguns minutos. As seguintes rodam a cada hora, ou quando você clicar em **Sincronizar agora**. Para mudar o intervalo, use `SINCRONIZAR_A_CADA_MIN` no `.env`. Fora do Docker, deixe `uv run python -m app.garmin.sincronizar` rodando na pasta `backend`.

O que se sabe de cada campo está em [docs/garmin.md](docs/garmin.md). O `.env` e a pasta `dados-garmin` ficam fora do git.

## Assinaturas

A cobrança dos planos por Pix ou cartão vem desligada. Quanto custa, como testar sem dinheiro e o que falta para cobrar de verdade está em [docs/pagamentos.md](docs/pagamentos.md).

## Backup

Com a `CHAVE_DE_CIFRAGEM` no `.env`, o painel guarda uma cópia cifrada do banco por dia na pasta `copias`. Planilha, provas e metas só existem ali, porque o Garmin não os tem. Veja como guardar fora do computador e como restaurar em [docs/backup.md](docs/backup.md).

O tempo de resposta da API e das telas com 5 anos de dados, e como medir de novo, está em [docs/desempenho.md](docs/desempenho.md).

O que foi conferido em acessibilidade, celular e navegadores está em [docs/acessibilidade.md](docs/acessibilidade.md).

## Sequência das tarefas

Siga as tarefas na ordem numerada. Cada uma só aparece depois daquelas de que depende. Os detalhes e os critérios de aceite estão em cada [issue](https://github.com/crisb2reis/monitoramento-esportivo/issues), e o andamento é acompanhado por lá.

```mermaid
flowchart LR
  A[Fase 1: Base] --> B[Fase 2: Dados do Garmin] --> C[Fase 3: Cálculos e estrutura] --> D[Fase 4: Telas] --> E[Fase 5: Verificação final]
```

### Fase 1. Base do projeto

O projeto sobe com um comando, com banco, entrada protegida e testes automáticos. A [#17](https://github.com/crisb2reis/monitoramento-esportivo/issues/17) começa aqui e só fecha quando todas as rotas estiverem prontas.

| Ordem | Tarefa | Depende de |
| --- | --- | --- |
| 1 | [#1 RNF01: Arquitetura com FastAPI, Next.js e PostgreSQL](https://github.com/crisb2reis/monitoramento-esportivo/issues/1) | nenhuma |
| 2 | [#23 RNF08: Testes automatizados e integração contínua](https://github.com/crisb2reis/monitoramento-esportivo/issues/23) | [#1](https://github.com/crisb2reis/monitoramento-esportivo/issues/1) |
| 3 | [#24 RNF09: Idioma, unidades, datas e fuso horário](https://github.com/crisb2reis/monitoramento-esportivo/issues/24) | [#1](https://github.com/crisb2reis/monitoramento-esportivo/issues/1) |
| 4 | [#5 RF04: Armazenamento dos dados no PostgreSQL](https://github.com/crisb2reis/monitoramento-esportivo/issues/5) | [#1](https://github.com/crisb2reis/monitoramento-esportivo/issues/1) |
| 5 | [#2 RF01: Acesso ao painel por um único usuário](https://github.com/crisb2reis/monitoramento-esportivo/issues/2) | [#1](https://github.com/crisb2reis/monitoramento-esportivo/issues/1) |
| 6 | [#17 RNF02: Segurança da chave, da sessão e da API](https://github.com/crisb2reis/monitoramento-esportivo/issues/17) | [#1](https://github.com/crisb2reis/monitoramento-esportivo/issues/1) |

### Fase 2. Dados do Garmin

Os dados chegam ao banco e se atualizam sozinhos. Na [#4](https://github.com/crisb2reis/monitoramento-esportivo/issues/4), valide primeiro quais campos a API entrega, principalmente o VO2 máx., porque a tela Evolução depende disso.

| Ordem | Tarefa | Depende de |
| --- | --- | --- |
| 7 | [#3 RF02: Cadastro da chave do Garmin e aviso de vencimento](https://github.com/crisb2reis/monitoramento-esportivo/issues/3) | [#2](https://github.com/crisb2reis/monitoramento-esportivo/issues/2) |
| 8 | [#4 RF03: Integração com a API Garmin Personal](https://github.com/crisb2reis/monitoramento-esportivo/issues/4) | [#1](https://github.com/crisb2reis/monitoramento-esportivo/issues/1), [#3](https://github.com/crisb2reis/monitoramento-esportivo/issues/3) |
| 9 | [#6 RF05: Sincronização dos dados do Garmin](https://github.com/crisb2reis/monitoramento-esportivo/issues/6) | [#4](https://github.com/crisb2reis/monitoramento-esportivo/issues/4), [#5](https://github.com/crisb2reis/monitoramento-esportivo/issues/5) |
| 10 | [#22 RNF07: Confiabilidade, registros e backup](https://github.com/crisb2reis/monitoramento-esportivo/issues/22) | [#6](https://github.com/crisb2reis/monitoramento-esportivo/issues/6) |

### Fase 3. Cálculos e estrutura das telas

Os indicadores e a navegação ficam prontos para todas as telas. As duas podem ser feitas em paralelo, e a [#8](https://github.com/crisb2reis/monitoramento-esportivo/issues/8) pode começar logo depois da [#2](https://github.com/crisb2reis/monitoramento-esportivo/issues/2).

| Ordem | Tarefa | Depende de |
| --- | --- | --- |
| 11 | [#7 RF06: Cálculo dos indicadores de treino](https://github.com/crisb2reis/monitoramento-esportivo/issues/7) | [#5](https://github.com/crisb2reis/monitoramento-esportivo/issues/5), [#6](https://github.com/crisb2reis/monitoramento-esportivo/issues/6) |
| 12 | [#8 RF07: Navegação, cabeçalho e estados comuns das telas](https://github.com/crisb2reis/monitoramento-esportivo/issues/8) | [#1](https://github.com/crisb2reis/monitoramento-esportivo/issues/1), [#2](https://github.com/crisb2reis/monitoramento-esportivo/issues/2) |

### Fase 4. Telas

Entregue uma tela por vez. Hoje e Atividades vêm primeiro porque permitem conferir os dados importados. Recordes vem antes de Metas porque as duas usam a busca do melhor 10 km.

| Ordem | Tarefa | Depende de |
| --- | --- | --- |
| 13 | [#9 RF08: Tela Hoje: sono e recuperação](https://github.com/crisb2reis/monitoramento-esportivo/issues/9) | [#7](https://github.com/crisb2reis/monitoramento-esportivo/issues/7), [#8](https://github.com/crisb2reis/monitoramento-esportivo/issues/8) |
| 14 | [#12 RF11: Tela Atividades: lista e detalhe](https://github.com/crisb2reis/monitoramento-esportivo/issues/12) | [#7](https://github.com/crisb2reis/monitoramento-esportivo/issues/7), [#8](https://github.com/crisb2reis/monitoramento-esportivo/issues/8) |
| 15 | [#10 RF09: Tela Treino: volume, zonas e carga](https://github.com/crisb2reis/monitoramento-esportivo/issues/10) | [#7](https://github.com/crisb2reis/monitoramento-esportivo/issues/7), [#8](https://github.com/crisb2reis/monitoramento-esportivo/issues/8) |
| 16 | [#13 RF12: Tela Calendário: carga e treinos do mês](https://github.com/crisb2reis/monitoramento-esportivo/issues/13) | [#7](https://github.com/crisb2reis/monitoramento-esportivo/issues/7), [#8](https://github.com/crisb2reis/monitoramento-esportivo/issues/8) |
| 17 | [#11 RF10: Tela Evolução: VO2 máx., ritmo e potência](https://github.com/crisb2reis/monitoramento-esportivo/issues/11) | [#4](https://github.com/crisb2reis/monitoramento-esportivo/issues/4), [#7](https://github.com/crisb2reis/monitoramento-esportivo/issues/7), [#8](https://github.com/crisb2reis/monitoramento-esportivo/issues/8) |
| 18 | [#15 RF14: Tela Comparar: dois treinos lado a lado](https://github.com/crisb2reis/monitoramento-esportivo/issues/15) | [#7](https://github.com/crisb2reis/monitoramento-esportivo/issues/7), [#8](https://github.com/crisb2reis/monitoramento-esportivo/issues/8) |
| 19 | [#16 RF15: Tela Recordes: melhores marcas e curva de potência](https://github.com/crisb2reis/monitoramento-esportivo/issues/16) | [#7](https://github.com/crisb2reis/monitoramento-esportivo/issues/7), [#8](https://github.com/crisb2reis/monitoramento-esportivo/issues/8) |
| 20 | [#14 RF13: Tela Metas: prova e objetivos do ano](https://github.com/crisb2reis/monitoramento-esportivo/issues/14) | [#7](https://github.com/crisb2reis/monitoramento-esportivo/issues/7), [#8](https://github.com/crisb2reis/monitoramento-esportivo/issues/8) |
| 21 | [#47 RF16: Tela Atividades: mapa do percurso](https://github.com/crisb2reis/monitoramento-esportivo/issues/47) | [#4](https://github.com/crisb2reis/monitoramento-esportivo/issues/4), [#12](https://github.com/crisb2reis/monitoramento-esportivo/issues/12) |
| 22 | [#50 RF17: Tela de entrada: landing page esportiva](https://github.com/crisb2reis/monitoramento-esportivo/issues/50) | [#2](https://github.com/crisb2reis/monitoramento-esportivo/issues/2) |
| 23 | [#52 RF18: Mais métricas do arquivo FIT](https://github.com/crisb2reis/monitoramento-esportivo/issues/52) | [#4](https://github.com/crisb2reis/monitoramento-esportivo/issues/4), [#12](https://github.com/crisb2reis/monitoramento-esportivo/issues/12) |
| 24 | [#51 RF19: Planilha de treino: importar ou criar](https://github.com/crisb2reis/monitoramento-esportivo/issues/51) | [#2](https://github.com/crisb2reis/monitoramento-esportivo/issues/2), [#8](https://github.com/crisb2reis/monitoramento-esportivo/issues/8) |
| 25 | [#53 RF20: Tela Atividades: enviar arquivo .FIT](https://github.com/crisb2reis/monitoramento-esportivo/issues/53) | [#5](https://github.com/crisb2reis/monitoramento-esportivo/issues/5), [#12](https://github.com/crisb2reis/monitoramento-esportivo/issues/12) |

### Fase 5. Verificação final

Medições e testes com as telas prontas. Siga esses requisitos desde a primeira tela: esta fase serve para conferir e fechar as issues.

| Ordem | Tarefa | Depende de |
| --- | --- | --- |
| 26 | [#19 RNF04: Desempenho das telas e da API](https://github.com/crisb2reis/monitoramento-esportivo/issues/19) | [#1](https://github.com/crisb2reis/monitoramento-esportivo/issues/1) |
| 27 | [#20 RNF05: Acessibilidade das telas e dos gráficos](https://github.com/crisb2reis/monitoramento-esportivo/issues/20) | [#8](https://github.com/crisb2reis/monitoramento-esportivo/issues/8) |
| 28 | [#21 RNF06: Uso no celular e em diferentes navegadores](https://github.com/crisb2reis/monitoramento-esportivo/issues/21) | [#8](https://github.com/crisb2reis/monitoramento-esportivo/issues/8) |
| 29 | [#18 RNF03: Privacidade e regras de uso dos dados do Garmin](https://github.com/crisb2reis/monitoramento-esportivo/issues/18) | [#3](https://github.com/crisb2reis/monitoramento-esportivo/issues/3), [#5](https://github.com/crisb2reis/monitoramento-esportivo/issues/5) |

### Fase 6. Várias contas

O plano completo está na [#58](https://github.com/crisb2reis/monitoramento-esportivo/issues/58). O cadastro está aberto desde a [#71](https://github.com/crisb2reis/monitoramento-esportivo/issues/71).

| Ordem | Tarefa | Depende de |
| --- | --- | --- |
| 30 | [#62 RNF10: Usuário próprio da API no banco](https://github.com/crisb2reis/monitoramento-esportivo/issues/62) | [#5](https://github.com/crisb2reis/monitoramento-esportivo/issues/5), [#17](https://github.com/crisb2reis/monitoramento-esportivo/issues/17) |
| 31 | [#64 RNF11: Limite de senhas erradas por conta](https://github.com/crisb2reis/monitoramento-esportivo/issues/64) | [#17](https://github.com/crisb2reis/monitoramento-esportivo/issues/17), [#62](https://github.com/crisb2reis/monitoramento-esportivo/issues/62) |
| 32 | [#66 RF21: Entrar com a conta Google](https://github.com/crisb2reis/monitoramento-esportivo/issues/66) | [#2](https://github.com/crisb2reis/monitoramento-esportivo/issues/2), [#17](https://github.com/crisb2reis/monitoramento-esportivo/issues/17), [#64](https://github.com/crisb2reis/monitoramento-esportivo/issues/64) |
| 33 | [#69 RF22: Tela de entrada: planos de assinatura](https://github.com/crisb2reis/monitoramento-esportivo/issues/69) | [#50](https://github.com/crisb2reis/monitoramento-esportivo/issues/50) |
| 34 | [#71 RF23: Painel administrativo de clientes](https://github.com/crisb2reis/monitoramento-esportivo/issues/71) | [#62](https://github.com/crisb2reis/monitoramento-esportivo/issues/62), [#66](https://github.com/crisb2reis/monitoramento-esportivo/issues/66) |
| 35 | [#75 RF24: Assinaturas pagas por Pix e cartão](https://github.com/crisb2reis/monitoramento-esportivo/issues/75) | [#69](https://github.com/crisb2reis/monitoramento-esportivo/issues/69), [#71](https://github.com/crisb2reis/monitoramento-esportivo/issues/71) |
| 36 | [#72 RF25: Limitar o painel aos esportes do plano](https://github.com/crisb2reis/monitoramento-esportivo/issues/72) | [#69](https://github.com/crisb2reis/monitoramento-esportivo/issues/69), [#71](https://github.com/crisb2reis/monitoramento-esportivo/issues/71) |

## Como trabalhar em cada tarefa

1. Confira se as tarefas das quais ela depende estão fechadas.
2. Crie uma branch e abra um pull request com `Closes #número` na descrição.
3. Feche a issue somente com todos os critérios de aceite atendidos.

Enquanto a integração com o Garmin não estiver pronta, é possível adiantar as telas com dados fictícios. Nesse caso, a issue só fecha depois da conferência com dados reais.

> **Atenção:** este repositório é público. Nunca envie a chave do Garmin, dados de saúde ou exportações pessoais, nem em testes, imagens ou issues.
