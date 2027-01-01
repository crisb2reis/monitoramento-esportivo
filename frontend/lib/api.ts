import 'server-only';
import { cache } from 'react';
import { notFound, redirect } from 'next/navigation';
import type { paths } from './contrato';
import { lerToken } from './sessao.ts';
import { paletaDe, type Paleta } from './tema.ts';

const BACKEND = process.env.BACKEND_URL ?? 'http://localhost:8000';
const TEMPO_LIMITE_MS = 10_000;

type Rota = keyof paths & `/api/${string}`;
type Resposta<R extends Rota> = paths[R] extends { get: { responses: { 200: { content: { 'application/json': infer T } } } } } ? T : never;
type Parametros = Record<string, string | number | undefined>;

/** O plano venceu, e o backend não entrega os dados. */
class PlanoVencido extends Error {}

/** Consulta o backend a partir do servidor. O navegador nunca fala direto com ele. */
async function pedir<R extends Rota>(rota: R, parametros: Parametros = {}, id?: number): Promise<Resposta<R>> {
  const url = new URL(id === undefined ? rota : rota.replace('{id}', String(id)), BACKEND);
  for (const [nome, valor] of Object.entries(parametros)) {
    if (valor !== undefined) url.searchParams.set(nome, String(valor));
  }
  const r = await fetch(url, { headers: await autorizacao(), cache: 'no-store', signal: AbortSignal.timeout(TEMPO_LIMITE_MS) });
  if (r.status === 401) redirect('/entrar');
  if (r.status === 402) throw new PlanoVencido();
  // 404: não existe. 422: endereço com valor inválido. Os dois levam à página "não encontrado".
  // 403: só o administrador vê. Para os outros, a tela não existe.
  if (r.status === 403 || r.status === 404 || r.status === 422) notFound();
  if (!r.ok) throw new Error(`O backend respondeu ${r.status} em ${rota}`);
  return r.json();
}

/** Como pedir, mas leva quem está com o plano vencido à tela em que dá para renovar. */
async function consultar<R extends Rota>(rota: R, parametros: Parametros = {}, id?: number): Promise<Resposta<R>> {
  try {
    return await pedir(rota, parametros, id);
  } catch (erro) {
    if (erro instanceof PlanoVencido) redirect('/assinatura');
    throw erro;
  }
}

/** Vazia com o plano vencido. cache() evita repetir a consulta dentro da mesma página. */
const situacaoSeAberta = cache(() =>
  pedir('/api/situacao').catch((erro) => {
    if (erro instanceof PlanoVencido) return null;
    throw erro;
  }),
);

const autorizacao = async (): Promise<Record<string, string>> => {
  const token = await lerToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
};

/** Se há uma sessão valendo, e não só um cookie guardado. Não muda de tela. */
export async function sessaoAberta(): Promise<boolean> {
  if (!(await lerToken())) return false;
  const r = await fetch(new URL('/api/eu', BACKEND), { headers: await autorizacao(), cache: 'no-store', signal: AbortSignal.timeout(TEMPO_LIMITE_MS) });
  return r.ok;
}

/** Envia uma ação de conta. Quem chama decide o que fazer com cada resposta. */
export async function enviar(metodo: 'POST' | 'PUT' | 'DELETE', rota: string, corpo?: object | Uint8Array<ArrayBuffer>, limiteMs = TEMPO_LIMITE_MS): Promise<Response> {
  const arquivo = corpo instanceof Uint8Array;
  return fetch(new URL(rota, BACKEND), {
    method: metodo,
    headers: { ...(await autorizacao()), 'Content-Type': arquivo ? 'application/octet-stream' : 'application/json' },
    body: arquivo ? corpo : corpo && JSON.stringify(corpo),
    cache: 'no-store',
    signal: AbortSignal.timeout(limiteMs),
  });
}

/** Envia um arquivo como veio. Ler um treino longo pode levar alguns segundos. */
export const enviarArquivo = async (rota: string, arquivo: Blob): Promise<Response> =>
  fetch(new URL(rota, BACKEND), {
    method: 'POST',
    headers: { ...(await autorizacao()), 'Content-Type': 'application/octet-stream' },
    body: arquivo,
    cache: 'no-store',
    signal: AbortSignal.timeout(120_000),
  });

/** Todos os dados da pessoa, em JSON. Com anos de histórico, demora mais que uma tela. */
export const baixarDados = async () =>
  fetch(new URL('/api/dados', BACKEND), { headers: await autorizacao(), cache: 'no-store', signal: AbortSignal.timeout(60_000) });

export const api = {
  conta: () => consultar('/api/conta'),
  eu: cache(() => consultar('/api/eu')),
  situacao: async () => (await situacaoSeAberta()) ?? redirect('/assinatura'),
  /** Para o topo, que também aparece nas telas abertas a quem está com o plano vencido. */
  situacaoSeAberta,
  garmin: cache(() => consultar('/api/garmin')),
  sincronizacao: cache(() => consultar('/api/sincronizacao')),
  assinatura: () => consultar('/api/assinatura'),
  hoje: () => consultar('/api/hoje'),
  treino: () => consultar('/api/treino'),
  evolucao: () => consultar('/api/evolucao'),
  planilha: (semana?: string) => consultar('/api/planilha', { semana }),
  metas: () => consultar('/api/metas'),
  recordes: () => consultar('/api/recordes'),
  atividades: (p: { modalidade?: string; limite?: number }) => consultar('/api/atividades', p),
  atividade: (id: number) => consultar('/api/atividades/{id}', {}, id),
  calendario: (mes?: string) => consultar('/api/calendario', { mes }),
  clientes: (p: { busca?: string; estado?: string; plano?: string; pagina?: number }) => consultar('/api/admin/clientes', p),
  cliente: (id: number) => consultar('/api/admin/clientes/{id}', {}, id),
  comparar: (a?: string, b?: string) => consultar('/api/comparar', { a, b }),
};

/** Se a consulta falhar, fica o azul. Quem avisa do erro, ou pede para entrar de novo, é a tela. */
export async function lerPaleta(): Promise<Paleta> {
  // O Next executa a página "não encontrado" também na de entrada, em que ninguém se identificou ainda.
  if (!(await lerToken())) return 'azul';
  return api.eu().then((eu) => paletaDe(eu.sexo), () => 'azul');
}
