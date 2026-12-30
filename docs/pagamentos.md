# Pagamentos

As assinaturas são pagas por Pix ou cartão de crédito, na página do Mercado Pago. A cobrança vem **desligada**: sem `MERCADO_PAGO_ACCESS_TOKEN` no `.env`, nada é cobrado e a tela **Assinatura** diz que as assinaturas ainda não abriram.

> **Antes de cobrar de verdade:** o contrato publicado pela Garmin proíbe obter renda com a API sem permissão escrita. Use só credenciais de teste até ter a resposta dela. Veja a [issue #58](https://github.com/crisb2reis/monitoramento-esportivo/issues/58).

## Quanto custa

Não há mensalidade nem taxa de adesão. Existe uma taxa por venda, descontada do que você recebe. Nenhuma opção pesquisada aceita cartão sem taxa.

Conferido em 30/12/2026, para receber R$ 19,90, R$ 24,90 e R$ 199,90:

| Serviço | Pix | Cartão de crédito à vista | Taxa em R$ no Pix | Taxa em R$ no cartão |
| --- | --- | --- | --- | --- |
| **Mercado Pago**, recebendo em 30 dias | 0,99% | 3,98% | 0,20 / 0,25 / 1,98 | 0,79 / 0,99 / 7,96 |
| Mercado Pago, recebendo na hora | 0,99% | 4,98% | 0,20 / 0,25 / 1,98 | 0,99 / 1,24 / 9,96 |
| Stripe | 1,19% | 3,99% + R$ 0,39 | 0,24 / 0,30 / 2,38 | 1,18 / 1,38 / 8,37 |
| Asaas, depois da promoção de 3 meses | R$ 1,99 | 2,99% + R$ 0,49 | 1,99 / 1,99 / 1,99 | 1,09 / 1,23 / 6,47 |

- Fontes: [Mercado Pago](https://www.mercadopago.com.br/ferramentas-para-vender/check-out), [Stripe](https://stripe.com/br/payments/pricing) e [Asaas](https://www.asaas.com/precos-e-taxas). As assinaturas da Stripe somam [0,7%](https://stripe.com/br/billing/subscriptions/pricing). O Asaas cobra à parte pelos avisos por e-mail, SMS e WhatsApp.
- A página do Mercado Pago foi lida em uma cópia sem data. Um [levantamento de 17/12/2026](https://www.abacatepay.com/blog/taxas-do-mercado-pago) cita 2,95% para o cartão em 30 dias. A taxa que vale é a da sua conta, em **Seu negócio > Custos**, onde também se escolhe o prazo para receber.
- O Mercado Pago foi escolhido porque a maioria dos valores daqui é pequena, e ele não tem parte fixa por venda.

## Como funciona

1. Em **Assinatura**, a pessoa escolhe o plano. O backend cria uma ordem no Mercado Pago ([Checkout Pro com Orders](https://www.mercadopago.com.br/developers/pt/docs/checkout-pro-orders/overview)) e a leva até a página dele.
2. Ela paga lá. O painel não vê o cartão nem manda dados dela: vão só o nome do plano, o valor e um código aleatório.
3. O Mercado Pago avisa o painel em `/avisos/mercado-pago`. O aviso só diz qual ordem mudou. O backend confere a assinatura dele e pergunta à API o que aconteceu.
4. Ao abrir **Assinatura**, o painel também consulta os pagamentos em aberto. Por isso funciona no seu computador, onde o aviso não chega.

Regras:

- **Não há renovação automática.** Cada pagamento vale por um mês ou um ano, no Pix e no cartão. A documentação de assinaturas do Mercado Pago que foi consultada não cita o Pix.
- Pagar antes do fim soma os dias que faltam, inclusive os do teste grátis.
- Quem está em dia com dois esportes só pode comprar o plano de um depois que o atual terminar.
- Boleto, cartão de débito e parcelamento ficam de fora.
- Uma devolução total ou uma contestação do cartão tira os dias que faltavam daquele pagamento. O teste grátis, outros pagamentos e o que o administrador liberou continuam. Uma devolução parcial não muda nada. As devoluções são feitas no site do Mercado Pago.
- Quem apaga a própria conta perde a assinatura. Se pagar depois, com a página de pagamento ainda aberta, só fica um aviso nos registros do backend, com o número da ordem, para o dono devolver o dinheiro.
- Os preços estão em `backend/app/pagamentos.py` e `frontend/lib/planos.ts`. Um teste falha se forem diferentes.

**Plano vencido:** as telas de dados fecham no dia seguinte ao último dia de uso e abrem de novo assim que o pagamento é confirmado. A regra fica em `backend/app/plano.py`. O limite do plano de um esporte é a [issue #72](https://github.com/crisb2reis/monitoramento-esportivo/issues/72).

## Testar sem dinheiro

1. Crie uma conta no [Mercado Pago](https://www.mercadopago.com.br/) e uma aplicação em [Suas integrações](https://www.mercadopago.com.br/developers/panel/app), com o produto Checkout Pro.
2. Copie o *Access Token* de **teste** para `MERCADO_PAGO_ACCESS_TOKEN` no `.env` e rode `docker compose up -d`.
3. Em **Assinatura**, escolha um plano e pague com a [conta de comprador e os cartões de teste](https://www.mercadopago.com.br/developers/pt/docs/checkout-pro-orders/integration-test-introduction). Volte ao painel pelo endereço dele e abra **Assinatura**.

## Cobrar de verdade

Falta, nesta ordem: a permissão da Garmin, o painel publicado com HTTPS e o `ENDERECO_DO_PAINEL` dele. Depois:

1. Em **Suas integrações > Webhooks**, cadastre `https://SEU-ENDERECO/avisos/mercado-pago` com o evento **Order (Mercado Pago)**.
2. Copie a assinatura secreta para `MERCADO_PAGO_ASSINATURA_SECRETA`. Sem ela, os avisos são recusados.
3. Troque o token de teste pelo de produção.

O proxy da hospedagem precisa repassar os cabeçalhos `x-signature` e `x-request-id` sem mudar.
