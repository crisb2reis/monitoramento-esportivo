import 'server-only';
import { cookies, headers } from 'next/headers';
import { veioPorHttps } from './protecao.ts';

const NOME = 'sessao';

export const lerToken = async () => (await cookies()).get(NOME)?.value;

const protegido = async () => ({
  httpOnly: true,
  // Atrás de um proxy com HTTPS o cookie só trafega cifrado. No uso local, em HTTP, isso o bloquearia.
  secure: veioPorHttps(await headers()),
  // Lax, e não strict: o cookie precisa vir junto quando o Google devolve a pessoa ao painel.
  sameSite: 'lax' as const,
});

export async function guardarToken(token: string, expiraEm: string) {
  (await cookies()).set(NOME, token, { ...(await protegido()), path: '/', expires: new Date(expiraEm) });
}

export const apagarToken = async () => (await cookies()).delete(NOME);

// Prova que a volta do Google é de uma entrada começada neste navegador. Só as rotas dela recebem o cookie.
const PEDIDO = 'google';
const ROTA = '/entrar/google';

export const lerPedido = async () => (await cookies()).get(PEDIDO)?.value;

export async function guardarPedido(pedido: string) {
  (await cookies()).set(PEDIDO, pedido, { ...(await protegido()), path: ROTA, maxAge: 600 });
}

export const apagarPedido = async () => (await cookies()).delete({ name: PEDIDO, path: ROTA });
