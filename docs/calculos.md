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
| Batimentos por km | Frequência cardíaca média × tempo em minutos ÷ distância em km |

## Histórico insuficiente

As cargas de 7 e de 42 dias e a média anterior ficam vazias quando a janela começa antes do primeiro dia com dados, ou antes do dia até onde as atividades do Garmin já foram buscadas. Sem isso, quem acabou de conectar o Garmin veria uma média menor que a real.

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
