'use client';

import { useRouter } from 'next/navigation';
import { startTransition } from 'react';

export default function Erro({ reset }: { reset: () => void }) {
  const router = useRouter();
  const tentar = () =>
    startTransition(() => {
      router.refresh();
      reset();
    });
  return (
    <main className="faixa aviso-pagina">
      <h2>Não deu para carregar esta tela</h2>
      <p>O servidor de dados não respondeu. Confira se o backend e o banco estão ligados.</p>
      <button type="button" className="botao cheio" onClick={tentar}>Tentar de novo</button>
    </main>
  );
}
