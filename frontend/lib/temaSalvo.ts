import 'server-only';
import { cookies, headers } from 'next/headers';
import { veioPorHttps } from './protecao.ts';
import { lerOpcao, type Tema } from './tema.ts';

const NOME = 'tema';
const UM_ANO_S = 365 * 24 * 60 * 60;

/** Lido no servidor, para a página já chegar no tema certo, sem piscar. */
export const lerTema = async (): Promise<Tema> => lerOpcao((await cookies()).get(NOME)?.value);

export async function guardarTema(tema: Tema) {
  const salvos = await cookies();
  if (tema === 'automatico') salvos.delete(NOME);
  else salvos.set(NOME, tema, { httpOnly: true, secure: veioPorHttps(await headers()), sameSite: 'lax', path: '/', maxAge: UM_ANO_S });
}
