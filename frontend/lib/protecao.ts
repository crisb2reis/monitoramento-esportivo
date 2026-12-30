type Cabecalhos = Pick<Headers, 'get'>;

const enderecoPedido = (h: Cabecalhos) => h.get('x-forwarded-host') ?? h.get('host') ?? '';
const ehLocal = (endereco: string) => /^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/.test(endereco);

/** O proxy na frente do painel informa se o pedido chegou por HTTPS. */
export const veioPorHttps = (h: Cabecalhos) => h.get('x-forwarded-proto')?.split(',')[0].trim() === 'https';

/** Chamada pelo Mercado Pago, e não por uma página. O backend confere a assinatura de cada aviso. */
const ROTA_DOS_AVISOS = '/avisos/mercado-pago';

/** Motivo para recusar o pedido, ou null quando ele pode seguir. */
export function recusar(metodo: string, h: Cabecalhos, rota = ''): string | null {
  const endereco = enderecoPedido(h);
  if (!ehLocal(endereco) && !veioPorHttps(h)) return 'Fora deste computador, o painel só abre por HTTPS.';
  if (metodo !== 'GET' && metodo !== 'HEAD' && rota !== ROTA_DOS_AVISOS) {
    // Uma ação só pode partir das páginas do próprio painel.
    const origem = h.get('origin');
    if (!origem || !URL.canParse(origem) || new URL(origem).host !== endereco) return 'Pedido vindo de outro site.';
  }
  return null;
}

export function cabecalhos(nonce: string, h: Cabecalhos, desenvolvimento = false): Record<string, string> {
  const regras = [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${desenvolvimento ? " 'unsafe-eval'" : ''}`,
    // Os gráficos usam o atributo style para posições e cores.
    "style-src 'self' 'unsafe-inline'",
    // As ruas do mapa, que só são pedidas quando a pessoa escolhe.
    "img-src 'self' data: https://tile.openstreetmap.org",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ];
  return {
    'Content-Security-Policy': regras.join('; '),
    'X-Content-Type-Options': 'nosniff',
    'Referrer-Policy': 'same-origin',
    'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
    ...(veioPorHttps(h) ? { 'Strict-Transport-Security': 'max-age=31536000' } : {}),
  };
}
