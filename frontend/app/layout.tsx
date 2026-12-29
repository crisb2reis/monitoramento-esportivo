import type { Metadata, Viewport } from 'next';
import type { ReactNode } from 'react';
import '@fontsource/barlow/latin-400.css';
import '@fontsource/barlow/latin-500.css';
import '@fontsource/barlow/latin-600.css';
import '@fontsource/barlow-condensed/latin-600.css';
import '@fontsource/barlow-condensed/latin-700.css';
import './estilo.css';

export const metadata: Metadata = {
  title: { default: 'Hoje | Monitoramento esportivo', template: '%s | Monitoramento esportivo' },
  icons: { icon: 'data:,' },
  robots: { index: false, follow: false },
};
export const viewport: Viewport = { themeColor: '#0f4a96' };

export default function Raiz({ children }: { children: ReactNode }) {
  return (
    <html lang="pt-BR">
      <body>{children}</body>
    </html>
  );
}
