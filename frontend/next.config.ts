import type { NextConfig } from 'next';

const config: NextConfig = {
  output: 'standalone',
  poweredByHeader: false,
  // O padrão é 1 MB nas ações. Cabe um arquivo de treino de 10 MB, o limite de lib/entrada.ts, e o restante do formulário.
  experimental: { serverActions: { bodySizeLimit: '11mb' }, proxyClientMaxBodySize: '11mb' },
};

export default config;
