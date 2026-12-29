'use client';

import { useActionState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { diaMes, diaMesAno, maiuscula } from '../lib/formato.ts';
import type { SituacaoDaSincronizacao } from '../lib/tipos.ts';

const CONFERIR_A_CADA_MS = 5_000;

function texto(s: SituacaoDaSincronizacao): string {
  switch (s.estado) {
    case 'aguardando':
      return 'A sincronização começa em instantes';
    case 'em_andamento':
      return s.historico_desde ? `Sincronizando. O histórico já vai até ${diaMesAno(s.historico_desde)}` : 'Sincronizando';
    default:
      return s.ultimo_sucesso_dia ? `Última sincronização completa: ${diaMes(s.ultimo_sucesso_dia)}, ${s.ultimo_sucesso_hora}` : 'Ainda não houve uma sincronização completa';
  }
}

/** Situação da sincronização em todas as telas. Enquanto ela roda, a página se atualiza sozinha. */
export function Sincronizacao({ situacao: s, acao }: { situacao: SituacaoDaSincronizacao; acao: () => Promise<string> }) {
  const router = useRouter();
  const [erro, enviar, enviando] = useActionState(acao, '');
  const ocupada = s.estado === 'aguardando' || s.estado === 'em_andamento';
  useEffect(() => {
    if (!ocupada) return;
    const relogio = setInterval(() => router.refresh(), CONFERIR_A_CADA_MS);
    return () => clearInterval(relogio);
  }, [ocupada, router]);
  return (
    <form action={enviar} onSubmit={(e) => { if (ocupada || enviando) e.preventDefault(); }} className="sincronizacao">
      <div role="status">
        <p>{texto(s)}</p>
        {s.mensagem && <p>{s.estado === 'parcial' ? 'Parte dos dados não veio' : 'A última tentativa falhou'}. {maiuscula(s.mensagem)}.</p>}
        {erro && <p>{erro}</p>}
      </div>
      <button type="submit" className="botao" aria-disabled={ocupada || enviando}>Sincronizar agora</button>
    </form>
  );
}
