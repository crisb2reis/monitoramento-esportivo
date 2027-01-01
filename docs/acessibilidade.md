# Acessibilidade, celular e navegadores

Metas: WCAG 2.2 no nível AA, larguras de 360 a 1440 px e as duas versões mais recentes de Chrome, Edge, Firefox e Safari.

## O que os testes conferem sozinhos

| O que | Onde |
| --- | --- |
| Regras automáticas do axe em todas as telas, com as tabelas abertas, e nos formulários com erro | `acessibilidade.spec.ts`, `metas.spec.ts`, `primeiro-acesso.ts` |
| As mesmas regras no tema escuro, na entrada e na criação da conta também | `tema.spec.ts`, `primeiro-acesso.ts` |
| Página de entrada: axe nos dois temas, teclado, larguras, controles de 44 px e nenhuma animação para quem pede menos movimento | `entrada.spec.ts` |
| Contraste das cores de textos e botões nos dois temas e nas duas paletas, e dos gráficos no tema escuro e na paleta rosa | `tema.test.ts` |
| As regras do axe em todas as telas com a paleta rosa, nos dois temas | `paleta.spec.ts` |
| Tab percorre todos os controles, e o foco está sempre visível | `acessibilidade.spec.ts` |
| Zoom de 200% sem rolagem lateral | `acessibilidade.spec.ts` |
| 360, 390, 768, 1280 e 1440 px sem rolagem lateral, com controles de 44 px de altura | `telas.spec.ts` |
| Os mesmos fluxos no Chrome, no Firefox e no WebKit, o motor do Safari | `.github/workflows/testes.yml` |

O Edge usa o mesmo motor do Chrome, então não tem uma execução própria. No calendário, em 360 px, cada dia tem 76 px de altura e pouco mais de 40 px de largura, porque os sete dias dividem a tela.

## Como as telas funcionam sem mouse e sem cor

- **Gráficos:** cada um tem uma descrição e "Ver em tabela", que mostra os mesmos valores por teclado, toque ou leitor de tela.
- **Mapa:** tem uma descrição com o nome e a distância do treino. O começo é um círculo vazado e o fim, um círculo cheio.
- **Cores:** nunca são a única pista. A corrida é um quadrado e o pedal, um círculo. Entre duas linhas, uma é tracejada. A carga do calendário tem de um a três pontos, e as zonas têm nome.
- **Tema:** segue o do aparelho. No topo das telas dá para escolher automático, claro ou escuro, e a escolha fica guardada por um ano naquele navegador. As cores dos dois temas ficam juntas no começo de `frontend/app/estilo.css`.
- **Paleta:** quem informa o sexo feminino em **Garmin**, na seção **Seu perfil**, vê tons de rosa nos dois temas. Só as cores mudam: formas, nomes e traços são os mesmos. As cores dos avisos de erro e de sucesso não mudam.
- **Avisos:** mudar um filtro, salvar e errar um campo são anunciados ao leitor de tela.
- **Menu:** o primeiro Tab oferece "Pular o menu".
- **Movimento:** o painel não tem animações.

## Falta conferir com uma pessoa

Os testes não substituem ouvir a tela. Com o NVDA no Windows, o VoiceOver no Mac ou no iPhone, ou o TalkBack no Android:

1. Entre no painel e abra Hoje. O título deve ser lido, e "Ver em tabela" deve abrir os valores do sono.
2. Em Atividades, escolha "Pedal". Deve ser lido "Tela atualizada" com o título.
3. Em Metas, envie o formulário de prova vazio. O erro de cada campo deve ser lido ao entrar nele.
