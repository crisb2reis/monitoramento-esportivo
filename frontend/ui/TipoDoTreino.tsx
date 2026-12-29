'use client';

import { useActionState } from 'react';
import { useFocoNaVolta } from './foco.ts';
import type { Detalhe, Modalidade, TipoDeTreino } from '../lib/tipos.ts';

const TIPOS: Record<Modalidade, [TipoDeTreino, string][]> = {
  corrida: [['longao', 'Longão'], ['rodagem_leve', 'Rodagem leve'], ['intervalado', 'Intervalado']],
  pedal: [['pedal_longo', 'Pedal longo'], ['pedal_resistencia', 'Pedal de resistência']],
};

/** Mostra o tipo calculado e deixa a pessoa escolher outro. */
export function TipoDoTreino({ a, acao }: { a: Detalhe; acao: (dados: FormData) => Promise<string> }) {
  const [envio, enviar, enviando] = useActionState(
    async (_: unknown, dados: FormData) => ({ erro: await acao(dados), escolha: String(dados.get('tipo')) }),
    null,
  );
  const formulario = useFocoNaVolta(envio);
  const tipos = TIPOS[a.modalidade];
  const salvo = a.tipo_corrigido ? (a.tipo ?? '') : '';
  // Depois de um erro, a escolha continua no campo.
  const valor = envio?.erro ? envio.escolha : salvo;
  const nome = tipos.find(([t]) => t === a.tipo)?.[1] ?? 'sem classificação';
  return (
    <form ref={formulario} action={enviar} className="tipo">
      <label>
        Tipo de treino
        {/* A chave refaz o campo quando o valor muda. */}
        <select key={valor} name="tipo" defaultValue={valor}>
          <option value="">{a.tipo_corrigido ? 'Calculado pelo painel' : `${nome} (calculado)`}</option>
          {tipos.map(([valor, rotulo]) => (
            <option key={valor} value={valor}>{rotulo}</option>
          ))}
        </select>
      </label>
      <button type="submit" className="botao" disabled={enviando}>Salvar tipo</button>
      <p role="status">{envio && !envio.erro && !enviando && 'Tipo salvo.'}</p>
      <p role="alert" className="erro">{envio?.erro}</p>
    </form>
  );
}
