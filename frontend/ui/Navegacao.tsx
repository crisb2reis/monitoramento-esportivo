'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { ROTAS } from './rotas.ts';

export function Navegacao() {
  const atual = usePathname();
  return (
    <nav aria-label="Telas">
      {ROTAS.map((t) => (
        <Link key={t.rota} href={t.rota} aria-current={t.rota === atual ? 'page' : undefined}>
          {t.nome}
        </Link>
      ))}
    </nav>
  );
}
