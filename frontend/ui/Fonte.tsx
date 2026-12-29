import { api } from '../lib/api.ts';
import { tentar } from '../lib/tentar.ts';

/** O guia de marca da Garmin pede a fonte ao lado do título de cada tela e de cada detalhe. */
export async function Fonte() {
  const s = await tentar(api.situacao());
  return s?.origem === 'garmin' ? <p className="fonte">Fonte: Garmin</p> : null;
}
