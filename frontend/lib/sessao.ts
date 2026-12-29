import 'server-only';
import { cookies, headers } from 'next/headers';
import { veioPorHttps } from './protecao.ts';

const NOME = 'sessao';

export const lerToken = async () => (await cookies()).get(NOME)?.value;

export async function guardarToken(token: string, expiraEm: string) {
  // Atrás de um proxy com HTTPS o cookie só trafega cifrado. No uso local, em HTTP, isso o bloquearia.
  const https = veioPorHttps(await headers());
  (await cookies()).set(NOME, token, {
    httpOnly: true,
    secure: https,
    sameSite: 'lax',
    path: '/',
    expires: new Date(expiraEm),
  });
}

export const apagarToken = async () => (await cookies()).delete(NOME);
