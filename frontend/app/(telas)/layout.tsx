import type { Viewport } from 'next';
import type { ReactNode } from 'react';
import { api } from '../../lib/api.ts';
import { corDaBarra, paletaDe, type Paleta } from '../../lib/tema.ts';
import { lerTema } from '../../lib/temaSalvo.ts';

/** Se a consulta falhar, fica o azul. Quem avisa do erro, ou pede para entrar de novo, é a tela. */
const lerPaleta = (): Promise<Paleta> => api.eu().then((eu) => paletaDe(eu.sexo), () => 'azul');

export async function generateViewport(): Promise<Viewport> {
  return { themeColor: corDaBarra(await lerTema(), await lerPaleta()) };
}

/** Lida no servidor, para a página já chegar com as cores certas. O restante está em estilo.css. */
export default async function Telas({ children }: { children: ReactNode }) {
  return <div data-paleta={await lerPaleta()}>{children}</div>;
}
