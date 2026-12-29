# Desempenho

Medido em 29/12/2026 com 5 anos de dados inventados: 1.826 dias, 2.000 atividades, 22.711 voltas e 10.665 marcas. O computador tinha 4 processadores, 16 GB de memória, Python 3.13, PostgreSQL 16 e Chromium.

## Metas

| O que | Meta |
| --- | --- |
| Resposta da API, em 95% dos pedidos (p95) | até 300 ms |
| Maior conteúdo visível (LCP) | até 2,5 s |
| Resposta a um toque (INP) | até 200 ms |
| Conteúdo que muda de lugar (CLS) | até 0,1 |

As telas leem só o PostgreSQL. A sincronização roda em outro processo e já grava prontas as melhores marcas e a curva de potência.

## API

100 pedidos por rota, em ordem sorteada, três ao mesmo tempo. Na segunda coluna, uma sincronização lia arquivos de uma hora de treino sem pausa entre eles, o que pesa mais do que uma de verdade.

| Rota | p95 parado | p95 sincronizando |
| --- | --- | --- |
| Hoje | 107 ms | 118 ms |
| Treino | 109 ms | 129 ms |
| Evolução | 185 ms | 184 ms |
| Atividades | 117 ms | 81 ms |
| Atividade | 88 ms | 114 ms |
| Calendário | 191 ms | 197 ms |
| Metas | 225 ms | 232 ms |
| Comparar | 183 ms | 171 ms |
| Recordes | 218 ms | 243 ms |
| Situação dos dados | 73 ms | 74 ms |
| Conexão do Garmin | 55 ms | 65 ms |
| Sincronização | 77 ms | 105 ms |

## Telas

A pior de 3 visitas, sem nada guardado no navegador. Celular simulado como no Lighthouse: tela de 412 × 823, processador 4 vezes mais lento, rede de 1,6 Mbps e 150 ms de espera. O INP é o pior toque no menu e, onde a tela tem, em um gráfico e em um botão.

| Tela | LCP | INP | CLS |
| --- | --- | --- | --- |
| Hoje | 0,63 s | 72 ms | 0,000 |
| Treino | 0,64 s | 56 ms | 0,000 |
| Evolução | 0,62 s | 72 ms | 0,000 |
| Atividades | 0,62 s | 72 ms | 0,000 |
| Calendário | 0,68 s | 72 ms | 0,000 |
| Metas | 0,70 s | 48 ms | 0,000 |
| Comparar | 0,69 s | 72 ms | 0,000 |
| Recordes | 0,66 s | 88 ms | 0,000 |

Na primeira medição o CLS era de 0,3 em todas as telas, porque o texto mudava de tamanho quando a fonte chegava. Agora, se a fonte demorar, a visita segue com a fonte do aparelho, e a do painel aparece a partir da próxima.

O Chrome toma o ajuste inicial da tela de celular por uma interação e deixaria esses pulos fora da conta. Por isso, até o primeiro toque a medição soma todos.

## Como repetir

Os comandos usam um banco próprio, terminado em `_medida`, que é apagado e enchido de novo a cada vez. Eles terminam com erro se alguma meta não for cumprida.

```bash
docker compose exec banco createdb -U painel painel_medida
cd backend && DATABASE_URL=postgresql+psycopg://painel:painel-local@localhost:5434/painel_medida uv run python -m medicoes.api
cd ../frontend && npx playwright test -c medicoes --trace off
```

Não rode os dois ao mesmo tempo. Eles não fazem parte dos testes automáticos, porque o tempo varia com a carga do servidor do GitHub.
