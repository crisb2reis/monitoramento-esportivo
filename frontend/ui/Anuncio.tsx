'use client';

import { useSearchParams } from 'next/navigation';
import { useEffect, useRef } from 'react';

/** Diz ao leitor de tela que um filtro mudou a tela. A troca de tela o Next.js já anuncia. */
export function Anuncio() {
  const busca = useSearchParams().toString();
  const rota = useRef('');
  const texto = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (rota.current === location.pathname) texto.current!.textContent = `Tela atualizada. ${document.querySelector('h1')?.textContent ?? ''}`;
    rota.current = location.pathname;
    // Vazio de novo, o próximo aviso é lido mesmo que o texto seja igual.
    const limpar = setTimeout(() => { texto.current!.textContent = ''; }, 3000);
    return () => clearTimeout(limpar);
  }, [busca]);
  return <p ref={texto} role="status" className="so-leitor" />;
}
