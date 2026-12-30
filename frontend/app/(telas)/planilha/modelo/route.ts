import { modeloDaPlanilha } from '../../../../lib/modelo.ts';
import { esportesDoPlano } from '../../../../lib/plano.ts';

/** Um CSV de exemplo, com datas das próximas semanas. */
export async function GET() {
  return new Response(modeloDaPlanilha(new Date().toISOString().slice(0, 10), await esportesDoPlano()), {
    headers: {
      'Content-Type': 'text/csv; charset=utf-8',
      'Content-Disposition': 'attachment; filename="modelo-planilha-de-treino.csv"',
      'Cache-Control': 'no-store',
    },
  });
}
