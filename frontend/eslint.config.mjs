import next from 'eslint-config-next/core-web-vitals';
import typescript from 'eslint-config-next/typescript';

const regras = [
  ...next,
  ...typescript,
  { ignores: ['.next/**', 'next-env.d.ts', 'lib/contrato.ts', 'test-results/**', 'playwright-report/**'] },
];

export default regras;
