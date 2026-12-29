import type { NextConfig } from 'next';

const config: NextConfig = {
  output: 'standalone',
  poweredByHeader: false,
  // O padrão é 1 MB. A planilha de treino pode ter 2 MB, e o formulário ocupa um pouco mais.
  experimental: { serverActions: { bodySizeLimit: '3mb' } },
};

export default config;
