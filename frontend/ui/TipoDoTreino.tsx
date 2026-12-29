'use client';

import { useActionState } from 'react';
import type { Detalhe, Modalidade, TipoDeTreino } from '../lib/tipos.ts';

const TIPOS: Record<Modalidade, [TipoDeTreino, string][]> = {
  corrida: [['longao', 'Longão'], ['rodagem_leve', 'Rodagem leve'], ['intervalado', 'Intervalado']],
  pedal: [['pedal_longo', 'Pedal longo'], ['pedal_resistencia', 'Pedal de resistência']],
};

/** Mostra o tipo calculado e deixa a pessoa escolher outro. */
export function TipoDoTreino({ a, acao }: { a: Detalhe; acao: (erro: string, dados: FormData) => Promise<string> }) {
  const [erro, enviar, enviando] = useActionState(acao, '');
  const tipos = TIPOS[a.modalidade];
  const nome = tipos.find(([t]) => t === a.tipo)?.[1] ?? 'sem classificação';
  return (
    <form action={enviar} className="tipo">
      <label>
        Tipo de treino
        {/* A chave refaz o campo quando o valor salvo muda. */}
        <select key={`${a.id}-${a.tipo_corrigido}-${a.tipo}`} name="tipo" defaultValue={a.tipo_corrigido ? (a.tipo ?? '') : ''}>
          <option value="">{a.tipo_corrigido ? 'Calculado pelo painel' : `${nome} (calculado)`}</option>
          {tipos.map(([valor, rotulo]) => (
            <option key={valor} value={valor}>{rotulo}</option>
          ))}
        </select>
      </label>
      <button type="submit" className="botao" disabled={enviando}>Salvar tipo</button>
      <p role="alert" className="erro">{erro}</p>
    </form>
  );
}
