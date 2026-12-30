import { api } from '../lib/api.ts';
import { tentar } from '../lib/tentar.ts';
import type { DetalheCompleto } from '../lib/tipos.ts';

type Origem = DetalheCompleto['origem'];

/** O guia de marca da Garmin pede a fonte ao lado do título de cada tela e de cada detalhe. */
export async function Fonte({ de }: { de?: Origem }) {
  const origem = de ?? (await tentar(api.situacaoSeAberta()))?.origem;
  if (origem === 'garmin') return <p className="fonte">Fonte: Garmin</p>;
  return origem === 'arquivo' ? <p className="fonte">Fonte: arquivo enviado por você</p> : null;
}
