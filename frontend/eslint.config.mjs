import next from 'eslint-config-next/core-web-vitals';
import typescript from 'eslint-config-next/typescript';

const regras = [
  ...next,
  ...typescript,
  {
    // Números, unidades e datas são escritos só por lib/formato.ts.
    files: ['app/**', 'ui/**'],
    rules: {
      'no-restricted-syntax': [
        'error',
        { selector: 'TemplateElement:not(:first-child)[value.raw=/^\\s?((s?\\u002F)?km|bpm|W|ms|h|min)(?![\\p{L}])/u]', message: 'Use as funções de lib/formato.ts para escrever unidades.' },
        { selector: 'JSXText[value=/^\\s?((s?\\u002F)?km|bpm|W|ms|h|min)(?![\\p{L}])/u]', message: 'Use as funções de lib/formato.ts para escrever unidades.' },
        { selector: 'MemberExpression[property.name=/^(toFixed|toLocale\\w*)$/]', message: 'Use as funções de lib/formato.ts para escrever números e datas.' },
      ],
    },
  },
  { ignores: ['.next/**', 'next-env.d.ts', 'lib/contrato.ts', 'test-results/**', 'playwright-report/**'] },
];

export default regras;
