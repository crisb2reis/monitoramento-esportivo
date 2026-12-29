import { baixarDados } from '../../lib/api.ts';

const falhou = () => new Response('Não deu para exportar. Tente de novo em instantes.', { status: 502, headers: { 'Content-Type': 'text/plain; charset=utf-8' } });

/** Entrega o arquivo com os dados da pessoa. O navegador nunca fala direto com o backend. */
export async function GET() {
  let r: Response;
  try {
    r = await baixarDados();
  } catch {
    return falhou();
  }
  // Só o caminho: o servidor não sabe por qual endereço o painel foi aberto.
  if (r.status === 401) return new Response(null, { status: 303, headers: { Location: '/entrar' } });
  if (!r.ok) return falhou();
  return new Response(r.body, {
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      'Content-Disposition': 'attachment; filename="monitoramento-esportivo.json"',
      'Cache-Control': 'no-store',
    },
  });
}
