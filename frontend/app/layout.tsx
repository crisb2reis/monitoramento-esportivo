import type { Metadata, Viewport } from 'next';
import type { ReactNode } from 'react';
import localFont from 'next/font/local';
import './estilo.css';

// Carregadas junto com a página e com uma reserva do mesmo tamanho, para o texto não pular.
const barlow = localFont({
  variable: '--fonte',
  src: [
    { path: '../node_modules/@fontsource/barlow/files/barlow-latin-400-normal.woff2', weight: '400' },
    { path: '../node_modules/@fontsource/barlow/files/barlow-latin-500-normal.woff2', weight: '500' },
    { path: '../node_modules/@fontsource/barlow/files/barlow-latin-600-normal.woff2', weight: '600' },
  ],
});
const condensada = localFont({
  variable: '--fonte-titulo',
  src: [
    { path: '../node_modules/@fontsource/barlow-condensed/files/barlow-condensed-latin-600-normal.woff2', weight: '600' },
    { path: '../node_modules/@fontsource/barlow-condensed/files/barlow-condensed-latin-700-normal.woff2', weight: '700' },
  ],
});

export const metadata: Metadata = {
  title: { default: 'Hoje | Monitoramento esportivo', template: '%s | Monitoramento esportivo' },
  icons: { icon: 'data:,' },
  robots: { index: false, follow: false },
};
export const viewport: Viewport = { themeColor: '#0f4a96' };

export default function Raiz({ children }: { children: ReactNode }) {
  return (
    <html lang="pt-BR" className={`${barlow.variable} ${condensada.variable}`}>
      <body>{children}</body>
    </html>
  );
}
