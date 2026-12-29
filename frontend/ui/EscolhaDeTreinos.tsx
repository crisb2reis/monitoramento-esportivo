'use client';

import { useRouter } from 'next/navigation';
import { useTransition } from 'react';
import { Carregando } from './Ir.tsx';
import { endereco } from '../lib/endereco.ts';

interface Props {
  a: number;
  b: number;
  cores: { a: string; b: string };
  opcoes: { id: number; nome: string }[];
}

export function EscolhaDeTreinos({ a, b, cores, opcoes }: Props) {
  const router = useRouter();
  const [carregando, iniciar] = useTransition();
  const mudar = (novo: { a?: string; b?: string }) =>
    iniciar(() => router.replace(endereco('/comparar', { a, b, ...novo }), { scroll: false }));
  const campo = (lado: 'a' | 'b', valor: number) => (
    <div className="campo">
      <label htmlFor={`treino-${lado}`}>
        <i className={`cor traco ${lado === 'b' ? 'tracejado' : ''}`} style={{ background: cores[lado], color: cores[lado] }} />
        Treino {lado.toUpperCase()}
      </label>
      <select id={`treino-${lado}`} value={valor} onChange={(e) => mudar({ [lado]: e.target.value })}>
        {opcoes.map((o) => (
          <option key={o.id} value={o.id}>{o.nome}</option>
        ))}
      </select>
    </div>
  );
  return (
    <div aria-busy={carregando} style={{ display: 'flex', flexWrap: 'wrap', gap: '16px 24px', maxWidth: 720, margin: '26px 0 30px' }}>
      {campo('a', a)}
      {campo('b', b)}
      {carregando && <Carregando />}
    </div>
  );
}
