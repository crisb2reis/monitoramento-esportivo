# Privacidade e uso dos dados do Garmin

Cada pessoa tem a própria conta e só vê os próprios dados. Quem instalou o painel é o administrador e vê a lista de clientes, sem os treinos nem os dados de saúde deles.

**A chave Personal do Garmin é só para uso da própria pessoa.** Antes de oferecer o painel ao público com dados do Garmin, é preciso outro tipo de acesso. Faltam também os termos e o consentimento para dados de saúde. O plano está na [#58](https://github.com/crisb2reis/monitoramento-esportivo/issues/58).

## O que é guardado

Só o que as telas usam: sono, HRV, frequência cardíaca de repouso, Body Battery ao acordar, VO2 máximo, atividades com voltas, melhores marcas, percurso, medidas do relógio e curvas do treino, como a de frequência cardíaca, planilha de treino, provas e metas. Do arquivo importado para a planilha ficam só os treinos, não o arquivo.

Da sua conta Google ficam o `sub`, o número que a identifica, e o e-mail. Os tokens são descartados. O painel guarda também as datas de criação da conta e da última entrada, o plano e o histórico do que o administrador mudou nela. O sexo é opcional: fica vazio até você escolher em **Seu perfil**, na tela **Garmin**. Serve só para as cores do painel, nunca é deduzido de outros dados e não aparece para o administrador na lista de clientes. O Google sabe quando você entra, mas não recebe dados de treino nem de saúde. Veja [google.md](google.md).

Os treinos chegam pelo Garmin ou por um arquivo .FIT que você envia em **Atividades**. O arquivo é lido na memória e descartado: ficam só esses dados. Ele tem localização e saúde, então não o publique nem o coloque no repositório.

O percurso é a linha do GPS com até cerca de 1.000 pontos por atividade. **Ele pode mostrar onde você mora**, porque o começo e o fim não são escondidos. Fica só no seu banco e nas cópias de backup, que são cifradas. Entra no arquivo exportado e sai junto com a atividade. Pense nisso antes de compartilhar o arquivo ou uma imagem do mapa.

Se a cobrança estiver ligada, o banco guarda de cada pagamento o plano, o valor, as datas, a situação e o número no Mercado Pago. Os dados do cartão e de quem pagou ficam só com o Mercado Pago, que recebe do painel o nome do plano, o valor e um código aleatório. Veja [pagamentos.md](pagamentos.md).

Nada é enviado a outros serviços, nem para análise de uso ou de erros. O painel fala com o Garmin, para buscar os seus dados, com o Google, na hora de entrar, e com o Mercado Pago, quando você assina um plano. Há mais uma exceção, que depende de você:

- **Mostrar ruas**, no mapa de uma atividade, faz o navegador buscar as imagens das ruas no [OpenStreetMap](https://operations.osmfoundation.org/policies/tiles/). Ele fica sabendo a região do mapa, o seu endereço de internet e o endereço do painel, mas não recebe o percurso nem os dados do treino. As ruas continuam ligadas ao trocar de treino, até você clicar em **Esconder ruas** ou sair da tela.

## Exportar

Em **Garmin**, "Baixar meus dados" entrega um arquivo JSON com tudo o que é seu. As medidas vêm com a unidade no nome: `_s` é segundos, `_m` é metros, `_ms` é milissegundos. A chave, a ligação com o Google, o e-mail, o plano e os dados fictícios não entram.

Se compartilhar o arquivo ou uma imagem das telas, mantenha a indicação "Fonte: Garmin".

## Apagar

- **Um treino enviado por arquivo:** abra o treino em **Atividades** e clique em **Excluir**.
- **Todos os dados importados:** em **Garmin**, desconecte e escolha apagar. Os treinos enviados por arquivo também saem. A planilha de treino, as provas e as metas ficam.
- **Tudo:** em **Garmin**, "Apagar tudo e recomeçar" pede para escrever "APAGAR TUDO" e apaga tudo o que é seu, inclusive a conta. As outras contas não mudam. A do administrador só pode ser apagada depois que cada cliente apagar a própria; um cliente suspenso precisa ser reativado para isso. Então o painel volta à configuração inicial. Para descartar o painel inteiro, com todas as contas, use `docker compose down -v`.

Os dados saem do banco na hora. **As cópias de backup não mudam:** os arquivos da pasta `copias` continuam lá, cifrados, até você apagar. Com o painel vazio, nenhuma cópia nova é feita, então as antigas também não saem sozinhas. Se ainda houver outras contas, as cópias diárias antigas são trocadas pelas novas. Apague a pasta e o que tiver copiado para outros lugares.

Se você usou `python -m app.garmin.baixar`, apague também a pasta `backend/dados-garmin`, que guarda as respostas originais do Garmin.

Apagar aqui não muda nada no Garmin Connect. Para o painel perder o acesso de vez, exclua também a chave na sua conta do Garmin. Para tirar o app da sua conta Google, use as [conexões com apps de terceiros](https://myaccount.google.com/connections).

## Indicação da fonte

Conferido em 29/12/2026 com o [guia de marca da API](https://developer.garmin.com/brand-guidelines/api-brand-guidelines/):

- "Fonte: Garmin" aparece logo abaixo do título de cada tela e em cada detalhe de treino ou de dia. O guia aceita só "Garmin" quando a API não informa o modelo do relógio.
- Ela não aparece com dados fictícios, que não vêm do Garmin.
- Um treino enviado por arquivo mostra "Fonte: arquivo enviado por você", porque outras marcas também usam o formato FIT.
- O arquivo exportado traz a fonte em cada tabela, e avisa quais campos foram calculados pelo painel.
- O logotipo da Garmin não é usado.
