# Dados do Garmin

O painel lê a [API Personal](https://developer.garmin.com/gc-developer-program/overview/) do Garmin com a chave da própria pessoa. Todo o código fica em `backend/app/garmin/`:

| Arquivo | O que faz |
| --- | --- |
| `cliente.py` | Faz as consultas, renova o token e divide os períodos |
| `erros.py` | Tipos de falha |
| `conversao.py` | Passa cada resposta para as colunas do banco |
| `fit.py` | Lê o arquivo de cada atividade |
| `metricas.py` | Tira as medidas, as curvas e a deriva cardíaca do arquivo |
| `marcas.py` | Acha os melhores trechos de cada atividade |
| `leitura.py` | Junta tudo e entrega linhas com as colunas do banco |
| `sincronizar.py` | Busca os períodos que faltam e grava no banco |
| `campos.py` | Mostra quais dados a conta tem, sem valores |

## O que cada consulta entrega

A coluna "Na documentação" vem dos formatos publicados para a API. A coluna "Conta real" só é preenchida depois de rodar `app.garmin.campos` com uma chave de verdade.

| Dado | Na documentação | Conta real |
| --- | --- | --- |
| Sono: duração, horários e pontuação | Sim | A conferir |
| Sono: tempo total em cada fase | Sim | A conferir |
| Sono: ordem das fases durante a noite | **Não.** Só o total de cada fase | A conferir |
| HRV da noite e faixa pessoal | Sim | A conferir |
| FC de repouso | Sim | A conferir |
| Body Battery ao acordar | Não vem pronto. O painel usa a leitura mais próxima do fim do sono, a até 30 minutos | A conferir |
| VO2 máx. de corrida e de pedal | Sim. Há relatos de que não aparece em toda conta | A conferir |
| Atividades: distância, tempo, FC média, potência, carga e tempo nas zonas | Sim | A conferir |
| Voltas, ritmo por quilômetro e potência por trecho | No arquivo FIT de cada atividade | A conferir |
| Percurso do GPS | No arquivo FIT de cada atividade | A conferir |
| Medidas do relógio e curvas do treino | No arquivo FIT de cada atividade. Dependem do relógio e dos sensores | A conferir |
| Tamanho do histórico | Não informa | A conferir |

Campo ausente é gravado como sem dado, nunca como zero. Números negativos também são tratados assim, porque o Garmin os usa para dizer que não mediu. Se faltar uma das cinco zonas, as cinco ficam sem dado, e o painel tenta as do arquivo da atividade.

## Limites e falhas

- Consultas por dia são divididas em blocos de 28 dias. A lista de atividades vem em páginas de 50.
- O painel faz no máximo um pedido por segundo. O Garmin não publica um limite, então esse número é uma escolha conservadora.

| Situação | O que o painel faz |
| --- | --- |
| Token vencido ou recusado (401) | Troca a chave por outro token e repete a consulta uma vez |
| Chave recusada na troca (401 ou 403) | Para e pede uma chave nova |
| Limite de uso (429) | Para na hora, sem insistir |
| Garmin fora do ar (5xx) ou sem resposta | Tenta mais duas vezes, com espera, e depois desiste |
| Registro em formato desconhecido | Fica de fora, e o resultado sai como parcial. Se nenhum servir, a consulta falha |
| Consulta recusada com a chave boa (outros 4xx) | Falha só naquela consulta |

Nenhuma mensagem de erro traz a resposta do Garmin nem a chave.

### Quando o painel não alcança o Garmin

Ao cadastrar a chave, a tela diz o motivo provável. Para testar só a conexão, sem usar nenhuma chave, rode na pasta do projeto, com o painel aberto:

```bash
docker compose exec backend python -c "import requests; print(requests.get('https://personal.connectapi.garmin.com', timeout=15).status_code)"
```

| Última linha | O que quer dizer |
| --- | --- |
| 404 ou 401 | O painel alcança o Garmin |
| 403 | Algo respondeu, mas pode ser um bloqueio da rede. Compare com outra rede |
| `NameResolutionError` | O Docker não achou o endereço. Confira a internet, desligue a VPN e reinicie o Docker |
| `SSLError` | Um antivírus, uma VPN ou a rede da empresa pode estar inspecionando as conexões. Libere o endereço neles |
| `Timeout` ou outro `ConnectionError` | Firewall, VPN ou Garmin fora do ar. Tente em outra rede |

## Sincronização

1. Consulta de novo os últimos 7 dias de cada tipo de dado, para pegar envios atrasados e correções. Se o painel ficou parado, volta até onde tinha chegado.
2. Completa até 12 meses de histórico, do mais novo para o mais antigo. Se o Garmin recusar os dias mais antigos em três sincronizações seguidas, o histórico para ali.
3. Baixa o arquivo de cada atividade nova. Um arquivo que falha vai para o fim da fila. O painel só desiste dele se o Garmin o recusar depois de cinco tentativas.

- **Interrupção:** cada bloco é gravado inteiro, junto com o progresso. Se algo cair, a próxima vez continua dali.
- **Uma por vez:** uma trava no PostgreSQL impede duas ao mesmo tempo e se solta sozinha se o processo cair.
- **Falhas:** um tipo de dado com problema não impede os outros, e o resultado fica como parcial. Chave recusada, limite de uso ou Garmin fora do ar encerram a tentativa.
- **Atividade apagada no Garmin:** sai do painel se estiver nos últimos dias consultados. Uma lista vazia ou com registros estranhos nunca apaga nada, porque pode ser uma falha.
- **Dados fictícios:** são removidos quando chega o primeiro dado real.
- **Chave trocada ou removida no meio:** a sincronização para e não grava mais nada.

## Corrida e pedal

O painel guarda só atividades dos grupos corrida e ciclismo do Garmin, incluindo trilha, esteira e rolo. Etapas de triatlo não entram, porque a lista traz apenas a atividade principal.

O ritmo e a potência por trecho descontam as pausas do relógio e ignoram o último trecho incompleto. Saltos isolados do sensor são descartados. Se a distância resultar em um ritmo impossível, a atividade fica sem esses trechos. Um salto menor, que não volta, ainda pode deixar um quilômetro rápido demais.

## Treino enviado por arquivo

Em **Atividades**, "Enviar arquivo .FIT" grava um treino sem usar a API. O código fica em `backend/app/envio.py` e usa a mesma leitura da sincronização. Os limites, em `TAMANHO_MAXIMO` e em `frontend/lib/entrada.ts`, precisam ser iguais.

- **O que vem do resumo do arquivo:** início, fuso, modalidade, nome do perfil do relógio, distância, duração, FC média, potência média e carga (`training_load_peak`). O restante vem dos registros, como nos arquivos baixados do Garmin.
- **Arquivo cortado ou alterado:** é recusado pela soma de verificação do FIT. Já a sincronização aproveita o que der para ler, porque não há como pedir outro arquivo.
- **O mesmo treino:** modalidade igual e início com até 1 minuto de diferença. O envio repetido é recusado. Se o treino chegar depois pela sincronização, a versão do Garmin assume o lugar da enviada e mantém o tipo escolhido por você.
- **Carga e médias:** sem o Garmin conectado, os dias sem arquivo contam como descanso. Envie todos os treinos do período para a tela Treino fazer sentido.

## Medidas do arquivo FIT

O resumo da atividade vem da mensagem `session`, e as curvas, das mensagens `record`. A tabela com os campos, as unidades e os limites é `MEDIDAS`, em `metricas.py`. Um valor fora dos limites é falha do sensor e fica sem dado.

| Medida | Campo no FIT | Precisa de |
| --- | --- | --- |
| FC máxima | `max_heart_rate` | Sensor de FC, do pulso ou da cinta |
| Efeito aeróbico e anaeróbico | `total_training_effect`, `total_anaerobic_training_effect` | Sensor de FC e relógio que calcule |
| Calorias | `total_calories` | |
| Respiração média | `enhanced_avg_respiration_rate` | Relógio ou cinta que meça |
| Cadência | `avg_cadence`, `max_cadence` | No pedal, sensor de cadência ou medidor de potência |
| Passada, contato, oscilação e razão vertical | `avg_step_length`, `avg_stance_time`, `avg_vertical_oscillation`, `avg_vertical_ratio` | Relógio, cinta ou sensor de corrida que meça |
| Subida, descida e altitude | `total_ascent`, `total_descent`, `enhanced_max_altitude` | GPS ou barômetro |
| Velocidade máxima | `enhanced_max_speed` | |
| Temperatura média | `avg_temperature` | Termômetro no relógio |
| Potência máxima e normalizada, limiar, intensidade e TSS | `max_power`, `normalized_power`, `threshold_power`, `intensity_factor`, `training_stress_score` | Medidor de potência |

- **Cadência:** o FIT conta as voltas de uma perna só. Na corrida, o painel dobra o número para mostrar passos por minuto. Zero quer dizer sem sensor, ou parado, e não entra nas médias das curvas.
- **Curvas:** frequência cardíaca, altitude, cadência e potência, e também velocidade no pedal. O treino é dividido em até 120 intervalos iguais, de no mínimo 10 segundos, e cada ponto é a média do seu. As pausas não contam. Um intervalo sem leitura vira uma lacuna. Se o relógio mudou de data no meio e o treino parece durar mais de 48 horas, ele fica sem curvas.
- **Mais de um resumo no arquivo**, como em um triatlo: as medidas ficam sem dado, porque não dá para saber qual é o da atividade.
- **VO2 máx.** não faz parte do formato público do FIT, então o painel não o lê daqui.

Na atualização que trouxe as medidas, os arquivos já lidos são baixados mais uma vez, como no percurso.

## Percurso

O arquivo FIT traz a latitude e a longitude em semicírculos: `graus = semicírculos × 180 / 2^31`. O painel converte e guarda um ponto a cada 5 metros, ou mais espaçado nos treinos longos, para ficar em cerca de 1.000 pontos. Trechos sem sinal viram uma linha reta. Saltos acima de 40 m/s separam a linha, e as partes bem menores que as outras, com menos de 5% dos pontos, são descartadas como falha do GPS.

Na atualização que trouxe o mapa, os arquivos já lidos são baixados mais uma vez. Os percursos aparecem aos poucos, do treino mais recente para o mais antigo.
