import 'server-only';
import { cookies, headers } from 'next/headers';

const NOME = 'sessao';

export const lerToken = async () => (await cookies()).get(NOME)?.value;

export async function guardarToken(token: string, expiraEm: string) {
  // Atrás de um proxy com HTTPS o cookie só trafega cifrado. No uso local, em HTTP, isso o bloquearia.
  const https = (await headers()).get('x-forwarded-proto') === 'https';
  (await cookies()).set(NOME, token, {
    httpOnly: true,
    secure: https,
    sameSite: 'lax',
    path: '/',
    expires: new Date(expiraEm),
  });
}

export const apagarToken = async () => (await cookies()).delete(NOME);
