import type { Viewport } from 'next';
import type { ReactNode } from 'react';
import { lerPaleta } from '../../lib/api.ts';
import { corDaBarra } from '../../lib/tema.ts';
import { lerTema } from '../../lib/temaSalvo.ts';

export async function generateViewport(): Promise<Viewport> {
  return { themeColor: corDaBarra(await lerTema(), await lerPaleta()) };
}

/** Lida no servidor, para a página já chegar com as cores certas. O restante está em estilo.css. */
export default async function Telas({ children }: { children: ReactNode }) {
  return <div data-paleta={await lerPaleta()}>{children}</div>;
}
