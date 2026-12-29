'use client';

import type { ComponentProps } from 'react';
import Link, { useLinkStatus } from 'next/link';

export const Carregando = () => <span role="status" className="carregando">Carregando os seus dados…</span>;

const EnquantoAbre = () => useLinkStatus().pending && <Carregando />;

/** Link entre telas e filtros. A tela atual fica no lugar, com um aviso, até os dados da próxima chegarem. */
export function Ir({ children, ...link }: ComponentProps<typeof Link>) {
  return (
    <Link {...link}>
      {children}
      <EnquantoAbre />
    </Link>
  );
}
