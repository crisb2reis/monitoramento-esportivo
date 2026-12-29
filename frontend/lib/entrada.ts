/** Lê o que a pessoa digita. Devolve null quando não dá para entender. */

/** "21,1" → 21.1 e "1.200" → 1200 */
export function lerNumero(texto: string): number | null {
  const t = texto.trim();
  if (!/^(\d+|\d{1,3}(\.\d{3})+)(,\d+)?$/.test(t) && !/^\d+\.\d{1,2}$/.test(t)) return null;
  // Com vírgula ou grupos de três, o ponto separa os milhares. Em "21.1", ele é a vírgula.
  return Number(/^\d+\.\d{1,2}$/.test(t) ? t : t.replaceAll('.', '').replace(',', '.'));
}

/** "1:45:00" → 6300 e "50:00" → 3000 */
export function lerTempo(texto: string): number | null {
  const m = /^(?:(\d{1,3}):)?(\d{1,3}):(\d{2})$/.exec(texto.trim());
  if (!m) return null;
  const [h, min, s] = [Number(m[1] ?? 0), Number(m[2]), Number(m[3])];
  return s > 59 || (m[1] !== undefined && min > 59) ? null : h * 3600 + min * 60 + s;
}

/** O mesmo limite de backend/app/envio.py. */
export const ARQUIVO_MAXIMO = 10 * 1024 * 1024;

/** Motivo para nem enviar o arquivo, ou vazio quando ele pode seguir. O conteúdo quem confere é o backend. */
export function recusarArquivo(arquivo: { size: number } | null): string {
  if (!arquivo?.size) return 'Escolha um arquivo .fit ou .zip.';
  return arquivo.size > ARQUIVO_MAXIMO ? 'O arquivo passa de 10 MB. O de um treino costuma ter menos de 5 MB.' : '';
}
