/** O que deu errado na entrada com o Google. Vai no endereço da tela só como código, nunca como texto. */
const AVISOS = {
  cancelado: 'A entrada com o Google foi cancelada. Tente de novo quando quiser.',
  incompleta: 'A entrada com o Google não foi concluída. Tente de novo, abrindo o painel pelo endereço configurado nele.',
  outra: 'Este navegador já está em outra conta do painel. Abra o painel e clique em Sair antes de entrar com outra conta Google.',
  ligar: 'Esta conta do painel ainda usa senha. Entre com ela para ligar a sua conta Google.',
  usada: 'Esta conta Google já é de outra conta do painel. Escolha outra. Para usar esta, clique em Agora não e em Sair, entre com ela, apague essa conta e volte a entrar com a senha.',
  suspensa: 'O acesso desta conta está suspenso. Fale com o administrador do painel.',
  google: 'O Google não respondeu. Tente de novo em instantes.',
  configuracao: 'O Google não aceitou a configuração deste painel. Confira o ID e o segredo do cliente e o endereço do painel no arquivo .env.',
  painel: 'O servidor de dados não respondeu. Tente de novo em instantes.',
} as const;

export type Aviso = keyof typeof AVISOS;

export const textoDoAviso = (codigo: string | undefined): string => (codigo && Object.hasOwn(AVISOS, codigo) ? AVISOS[codigo as Aviso] : '');

const POR_CODIGO: Record<number, Aviso> = { 400: 'incompleta', 403: 'outra', 409: 'ligar', 422: 'incompleta', 423: 'suspensa', 502: 'google', 503: 'configuracao' };
export const avisoDaResposta = (codigo: number): Aviso => POR_CODIGO[codigo] ?? 'painel';

/** Só o caminho, quando é do painel: o servidor não sabe por qual endereço ele foi aberto. */
export const irPara = (destino: string, aviso?: Aviso) =>
  new Response(null, { status: 303, headers: { Location: aviso ? `${destino}?aviso=${aviso}` : destino, 'Cache-Control': 'no-store' } });
