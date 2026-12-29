import type { Metadata, Viewport } from 'next';
import { Suspense, type ReactNode } from 'react';
import localFont from 'next/font/local';
import { Anuncio } from '../ui/Anuncio.tsx';
import './estilo.css';

// optional: se a fonte demorar, a visita segue com a do aparelho, e o texto não pula no meio da leitura.
const barlow = localFont({
  variable: '--fonte',
  display: 'optional',
  src: [
    { path: '../node_modules/@fontsource/barlow/files/barlow-latin-400-normal.woff2', weight: '400' },
    { path: '../node_modules/@fontsource/barlow/files/barlow-latin-500-normal.woff2', weight: '500' },
    { path: '../node_modules/@fontsource/barlow/files/barlow-latin-600-normal.woff2', weight: '600' },
  ],
});
const condensada = localFont({
  variable: '--fonte-titulo',
  display: 'optional',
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
      <body>
        {children}
        <Suspense><Anuncio /></Suspense>
      </body>
    </html>
  );
}
