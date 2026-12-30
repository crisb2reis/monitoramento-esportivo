'use client';

import { useActionState } from 'react';
import type { Retorno } from '../lib/acoes.ts';
import { reais } from '../lib/formato.ts';
import { OPCOES } from '../lib/planos.ts';
import { useFocoNaVolta } from './foco.ts';

export function EscolhaDoPlano({ acao }: { acao: (retorno: Retorno, dados: FormData) => Promise<Retorno> }) {
  const [retorno, enviar, enviando] = useActionState(acao, { erro: '', certo: '' });
  const formulario = useFocoNaVolta(retorno);
  return (
    <form ref={formulario} action={enviar} className="acesso">
      <fieldset>
        <legend>Plano</legend>
        {OPCOES.map((o) => (
          <label className="opcao" key={o.valor}>
            <input type="radio" name="opcao" value={o.valor} required />
            <span>{o.nome}: <strong>{reais(o.centavos)}</strong> por {o.periodo}</span>
          </label>
        ))}
      </fieldset>
      <p>Você paga por Pix ou cartão de crédito na página do Mercado Pago. O painel não vê os dados do seu cartão.</p>
      <p role="alert" className="erro">{retorno.erro}</p>
      <button type="submit" className="botao cheio" disabled={enviando}>{enviando ? 'Abrindo o Mercado Pago' : 'Ir para o pagamento'}</button>
    </form>
  );
}
