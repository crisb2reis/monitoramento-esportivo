import 'server-only';
import { cache } from 'react';
import { notFound } from 'next/navigation';
import type { paths } from './contrato';

const BACKEND = process.env.BACKEND_URL ?? 'http://localhost:8000';
const TEMPO_LIMITE_MS = 10_000;

type Rota = keyof paths & `/api/${string}`;
type Resposta<R extends Rota> = paths[R] extends { get: { responses: { 200: { content: { 'application/json': infer T } } } } } ? T : never;
type Parametros = Record<string, string | number | undefined>;

/** Consulta o backend a partir do servidor. O navegador nunca fala direto com ele. */
async function consultar<R extends Rota>(rota: R, parametros: Parametros = {}, id?: number): Promise<Resposta<R>> {
  const url = new URL(id === undefined ? rota : rota.replace('{id}', String(id)), BACKEND);
  for (const [nome, valor] of Object.entries(parametros)) {
    if (valor !== undefined) url.searchParams.set(nome, String(valor));
  }
  const r = await fetch(url, { cache: 'no-store', signal: AbortSignal.timeout(TEMPO_LIMITE_MS) });
  // 404: não existe. 422: endereço com valor inválido. Os dois levam à página "não encontrado".
  if (r.status === 404 || r.status === 422) notFound();
  if (!r.ok) throw new Error(`O backend respondeu ${r.status} em ${rota}`);
  return r.json();
}

export const api = {
  // cache() evita repetir a consulta dentro da mesma página.
  situacao: cache(() => consultar('/api/situacao')),
  hoje: () => consultar('/api/hoje'),
  treino: () => consultar('/api/treino'),
  evolucao: () => consultar('/api/evolucao'),
  atividades: (p: { modalidade?: string; limite?: number }) => consultar('/api/atividades', p),
  atividade: (id: number) => consultar('/api/atividades/{id}', {}, id),
  calendario: (mes?: string) => consultar('/api/calendario', { mes }),
  comparar: (a?: string, b?: string) => consultar('/api/comparar', { a, b }),
};
