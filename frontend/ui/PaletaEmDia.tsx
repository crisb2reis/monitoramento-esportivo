'use client';

import { useLayoutEffect } from 'react';
import type { Paleta } from '../lib/tema.ts';

/** O layout não é refeito ao trocar de tela, e a conta ou o perfil podem ter mudado em outra aba. */
export function PaletaEmDia({ paleta }: { paleta: Paleta }) {
  useLayoutEffect(() => {
    document.querySelector<HTMLElement>('[data-paleta]')?.setAttribute('data-paleta', paleta);
  });
  return null;
}
