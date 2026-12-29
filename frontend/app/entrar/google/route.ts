import { enviar } from '../../../lib/api.ts';
import type { components } from '../../../lib/contrato';
import { irPara, type Aviso } from '../../../lib/google.ts';
import { guardarPedido } from '../../../lib/sessao.ts';

/** Começa a entrada: guarda o pedido neste navegador e leva a pessoa ao Google. */
export async function GET() {
  let r: Response;
  try {
    r = await enviar('POST', '/api/google/inicio');
  } catch {
    return irPara('/entrar', 'painel');
  }
  if (!r.ok) return irPara('/entrar', (r.status === 503 ? 'configuracao' : 'painel') satisfies Aviso);
  const { endereco, pedido }: components['schemas']['Inicio'] = await r.json();
  await guardarPedido(pedido);
  return irPara(endereco);
}
