export type Busca = Promise<Record<string, string | string[] | undefined>>;

/** Primeiro valor de um parâmetro do endereço. */
export async function parametro(busca: Busca, nome: string): Promise<string | undefined> {
  const v = (await busca)[nome];
  return (Array.isArray(v) ? v[0] : v) || undefined;
}

/** Monta "/rota?a=1&b=2" sem os valores vazios. */
export function endereco(rota: string, parametros: Record<string, string | number | undefined>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(parametros)) if (v !== undefined && v !== '') q.set(k, String(v));
  const texto = q.toString();
  return texto ? `${rota}?${texto}` : rota;
}
