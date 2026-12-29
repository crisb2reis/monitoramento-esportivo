'use client';

import { usePathname } from 'next/navigation';
import { ROTAS } from './rotas.ts';
import { Ir } from './Ir.tsx';

export function Navegacao() {
  const atual = usePathname();
  return (
    <nav aria-label="Telas">
      {ROTAS.map((t) => (
        <Ir key={t.rota} href={t.rota} aria-current={t.rota === atual ? 'page' : undefined}>
          {t.nome}
        </Ir>
      ))}
    </nav>
  );
}
