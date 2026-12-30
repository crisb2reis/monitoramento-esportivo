import { api, enviar, sessaoAberta } from '../../../../lib/api.ts';
import type { components } from '../../../../lib/contrato';
import { avisoDaResposta, irPara, type Aviso } from '../../../../lib/google.ts';
import { apagarPedido, guardarToken, lerPedido } from '../../../../lib/sessao.ts';

/** O Google devolve a pessoa para cá, com um código que só o backend consegue usar. */
export async function GET(volta: Request) {
  // Quem já entrou com a senha está ligando a conta, e volta para essa etapa.
  const falhou = async (aviso: Aviso) => {
    const ligando = await sessaoAberta().then(async (aberta) => aberta && (await api.eu()).com_senha).catch(() => false);
    // Quem já está ligando a conta só recebe um 409 se a conta Google for de outra pessoa.
    return irPara(ligando ? '/ligar' : '/entrar', ligando && aviso === 'ligar' ? 'usada' : aviso);
  };

  const pedido = await lerPedido();
  // Vale uma vez, dê certo ou não.
  await apagarPedido();
  const busca = new URL(volta.url).searchParams;
  if (busca.get('error') === 'access_denied') return falhou('cancelado');
  const [codigo, state] = [busca.get('code'), busca.get('state')];
  if (!pedido || !codigo || !state) return falhou('incompleta');

  let r: Response;
  try {
    r = await enviar('POST', '/api/google/entrada', { pedido, codigo, state });
  } catch {
    return falhou('painel');
  }
  if (!r.ok) return falhou(avisoDaResposta(r.status));
  const acesso: components['schemas']['Acesso'] = await r.json();
  await guardarToken(acesso.token, acesso.expira_em);
  return irPara('/');
}
