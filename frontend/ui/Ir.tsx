'use client';

import type { ComponentProps } from 'react';
import Link, { useLinkStatus } from 'next/link';

function Carregando() {
  const { pending } = useLinkStatus();
  return pending && <span role="status" className="carregando">Carregando os seus dados…</span>;
}

/** Link entre telas e filtros. A tela atual fica no lugar, com um aviso, até os dados da próxima chegarem. */
export function Ir({ children, ...link }: ComponentProps<typeof Link>) {
  return (
    <Link {...link}>
      {children}
      <Carregando />
    </Link>
  );
}
