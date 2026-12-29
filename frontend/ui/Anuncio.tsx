'use client';

import { usePathname, useSearchParams } from 'next/navigation';
import { useEffect, useRef } from 'react';

/** Diz ao leitor de tela que um filtro mudou a tela. A troca de tela o Next.js já anuncia. */
export function Anuncio() {
  const rota = usePathname();
  const busca = useSearchParams().toString();
  const antes = useRef({ rota: '', busca: '' });
  const texto = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    const [novos, velhos] = [new URLSearchParams(busca), new URLSearchParams(antes.current.busca)];
    const mesmaTela = antes.current.rota === rota && antes.current.busca !== busca;
    antes.current = { rota, busca };
    texto.current!.textContent = '';
    if (!mesmaTela) return;
    // Escolher um dia ou um treino muda só o painel ao lado.
    const detalhe = ['dia', 'id'].some((p) => novos.has(p) && novos.get(p) !== velhos.get(p)) && document.querySelector('[data-detalhe] h2');
    texto.current!.textContent = `Tela atualizada. ${(detalhe || document.querySelector('h1'))?.textContent ?? ''}`;
    // Vazio de novo, o próximo aviso é lido mesmo que o texto seja igual.
    const limpar = setTimeout(() => { texto.current!.textContent = ''; }, 3000);
    return () => clearTimeout(limpar);
  }, [rota, busca]);
  return <p ref={texto} role="status" className="so-leitor" />;
}
