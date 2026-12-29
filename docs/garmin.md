# Dados do Garmin

O painel lê a [API Personal](https://developer.garmin.com/gc-developer-program/overview/) do Garmin com a chave da própria pessoa. Todo o código fica em `backend/app/garmin/`:

| Arquivo | O que faz |
| --- | --- |
| `cliente.py` | Faz as consultas, renova o token e divide os períodos |
| `erros.py` | Tipos de falha |
| `conversao.py` | Passa cada resposta para as colunas do banco |
| `fit.py` | Lê o arquivo de cada atividade |
| `leitura.py` | Junta tudo e entrega linhas prontas para gravar |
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
| Tamanho do histórico | Não informa | A conferir |

Campo ausente é gravado como sem dado, nunca como zero. Números negativos também são tratados assim, porque o Garmin os usa para dizer que não mediu.

## Limites e falhas

- Consultas por dia são divididas em blocos de 28 dias. A lista de atividades vem em páginas de 50.
- O painel faz no máximo um pedido por segundo. O Garmin não publica um limite, então esse número é uma escolha conservadora.

| Situação | O que o painel faz |
| --- | --- |
| Token vencido ou recusado (401) | Troca a chave por outro token e repete a consulta uma vez |
| Chave recusada na troca (401 ou 403) | Para e pede uma chave nova |
| Limite de uso (429) | Para na hora, sem insistir |
| Garmin fora do ar (5xx) ou sem resposta | Tenta mais duas vezes, com espera, e depois desiste |
| Consulta recusada com a chave boa (outros 4xx) | Falha só naquela consulta |

Nenhuma mensagem de erro traz a resposta do Garmin nem a chave.

## Corrida e pedal

O painel guarda só atividades dos grupos corrida e ciclismo do Garmin, incluindo trilha, esteira e rolo. Etapas de triatlo não entram, porque a lista traz apenas a atividade principal.

O ritmo e a potência por trecho descontam as pausas do relógio e ignoram o último trecho incompleto.
