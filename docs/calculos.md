# Cálculos do painel

Todas as fórmulas ficam em `backend/app/calculos.py` e são usadas por todas as telas. Elas são refeitas a cada consulta, então incluir, corrigir ou apagar uma atividade já vale em todo lugar. O que não tem dado fica vazio, nunca zero.

| Indicador | Como é calculado |
| --- | --- |
| Carga do dia | Soma da carga das atividades do dia. Dia sem treino conta zero |
| Carga de 7 e de 42 dias | Soma da carga na janela, dividida por 7 ou 42 |
| Diferença de carga | Carga de 7 dias dividida pela de 42, menos 1, em % |
| Nível de carga do dia | Leve abaixo de 60, média de 60 a 99, alta a partir de 100 |
| Dias sem treino no mês | Dias já encerrados sem atividade, a partir do primeiro dia com dados |
| Volume da semana | Distância e tempo por modalidade, de segunda a domingo. A semana em andamento não entra |
| Média anterior | Tempo das 4 semanas antes da última completa, dividido por 4 |
| Tempo em zonas | Soma do tempo em cada zona, de Z1 a Z5. Atividade sem frequência cardíaca fica de fora |
| Ritmo | Tempo dividido pela distância, em minutos por km |
| Velocidade | Distância dividida pelo tempo, em km/h |
| Ritmo por km e potência por trecho | Vêm do arquivo do relógio. Veja [garmin.md](garmin.md#corrida-e-pedal) |
| Ritmo leve do mês | Tempo total dividido pela distância total das rodagens leves do mês |
| Potência em 20 min do mês | A maior média de 20 minutos entre os pedais do mês |
| Deriva cardíaca | Quanto a velocidade (corrida) ou a potência (pedal) por batimento caiu da primeira para a segunda metade, em %. Veja [abaixo](#deriva-cardíaca) |
| Batimentos por km | Frequência cardíaca média × tempo em minutos ÷ distância em km |

## Deriva cardíaca

O painel divide o treino em duas metades de mesmo tempo, sem as pausas. Em cada uma, calcula a velocidade ou a potência média dividida pela frequência cardíaca média. A deriva é `(1 − segunda ÷ primeira) × 100`. É a mesma ideia do [desacoplamento aeróbico](https://help.trainingpeaks.com/hc/en-us/articles/204071724-Aerobic-Decoupling-and-Efficiency-Factor), mas com a potência média no lugar da normalizada, então os números podem ser diferentes dos de outros programas.

Ela fica sem dado em treinos com menos de 40 minutos, quando faltam leituras em mais de 20% de uma das metades, nos pedais sem medidor de potência e nos intervalados, em que o esforço muda de propósito. Subidas, vento e calor também mudam o resultado.

## Histórico insuficiente

As cargas de 7 e de 42 dias e a média anterior ficam vazias quando a janela começa antes do primeiro dia com dados, ou antes do dia até onde as atividades do Garmin já foram buscadas. Sem isso, quem acabou de conectar o Garmin veria uma média menor que a real.

## Recordes

O painel procura o melhor trecho contínuo dentro do arquivo de cada atividade, em qualquer ponto dela.

- **Corrida:** o menor tempo em 1, 5, 10 e 15 km no ano. A marca anterior é a melhor do ano antes do dia do recorde. Empatar não conta como recorde novo.
- **Pedal:** a maior potência média de 5 segundos a 60 minutos, nos últimos 90 dias e nos 90 anteriores.
- **Pausas:** contam no tempo. Um trecho com parada no meio não é contínuo.
- **Falhas de GPS:** um trecho não pode passar por um avanço acima de 12 m/s. Se algum trecho for mais rápido que os recordes mundiais, ou se houver cinco avanços assim, a atividade inteira fica sem marcas, porque costuma ser o relógio ligado no carro. Um carro lento, em ritmo que uma pessoa consegue correr, não dá para distinguir.
- **Falhas de potência:** leitura vazia, acima de 2.500 W ou depois de mais de 10 segundos sem registro conta como zero. Se alguma média passar do que os melhores do mundo conseguem, a atividade fica sem marcas.
- **Atividade excluída:** as marcas dela saem junto, e o recorde volta para a próxima melhor.

Os números podem ser diferentes dos recordes do Garmin Connect, que usa outras regras.

## Metas

- **Estimativa da prova:** fórmula de Riegel, `T2 = T1 × (D2 / D1)^1,06`, em que `T1` é o melhor 10 km contínuo do mês e `D2` é a distância da prova. É um cálculo do painel, não um dado do Garmin.
- **Mês da base:** o atual ou, se ele ainda não tiver um 10 km, o anterior. Sem nenhum dos dois, não há estimativa. Provas que já passaram também não têm.
- **Longões:** os das últimas 8 semanas, com a parte da distância da prova que cada um representa.
- **Metas do ano:** somam as corridas ou os pedais com data no ano, ou contam as noites com pelo menos o tempo de sono escolhido. O percentual é arredondado para baixo, para só chegar a 100% quando a meta foi mesmo atingida.
- **Estados:** a meta fica atingida assim que o total chega ao alvo. Se o ano acaba antes disso, fica encerrada.

## Planilha

- **Feito:** há uma atividade da mesma modalidade no mesmo dia. Distância e duração não precisam bater. Cada atividade cumpre um só treino, na ordem do dia.
- **Não feito:** o dia passou e o painel já tem dados de um dia depois dele, com as atividades também consultadas. Até lá, aparece como sem dados, porque o relógio ainda pode sincronizar.
- **Totais da semana:** somam só os treinos que têm distância ou duração planejada.

## Comparação de longões

A tela Comparar oferece só corridas do tipo longão. A sugestão inicial é o longão mais recente e outro de distância parecida, de preferência pelo menos 28 dias antes.

## Tipo de treino

A regra usa o tempo nas zonas e a duração. A primeira linha que servir decide:

| Modalidade | Condição | Tipo |
| --- | --- | --- |
| Corrida | 25% do tempo ou mais em Z4 e Z5 | Intervalado |
| Corrida | Longa | Longão |
| Corrida | As demais, com frequência cardíaca | Rodagem leve |
| Corrida | As demais, sem frequência cardíaca | Sem classificação |
| Pedal | Longo | Pedal longo |
| Pedal | Os demais | Pedal de resistência |

Um treino é **longo** quando dura 90 minutos na corrida ou 150 no pedal. Também é longo quando dura pelo menos 30% mais que o costume: a mediana dos treinos da mesma modalidade nos 42 dias anteriores, se houver pelo menos 5.

A regra pode errar. Você pode escolher outro tipo no detalhe da atividade, e a sincronização mantém a escolha. Ela só volta ao cálculo se você trocar o esporte da atividade no Garmin.
