import type { ReactNode } from 'react';

/** Tabela que rola sozinha quando não cabe. Recebe o foco, para rolar também pelo teclado. */
export function Rolagem({ nome, children }: { nome: string; children: ReactNode }) {
  return <div className="rolagem" role="region" aria-label={nome} tabIndex={0}>{children}</div>;
}
