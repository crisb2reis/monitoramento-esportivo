export const TEMAS = ['automatico', 'claro', 'escuro'] as const;
export type Tema = (typeof TEMAS)[number];

/** Sem escolha, ou com um valor desconhecido, vale o tema do aparelho. */
export const lerOpcao = (v?: string): Tema => TEMAS.find((t) => t === v) ?? 'automatico';

export type Paleta = 'azul' | 'rosa';

/** Só quem informou "feminino" vê o rosa. Sem resposta, nada é deduzido. */
export const paletaDe = (sexo?: string | null): Paleta => (sexo === 'feminino' ? 'rosa' : 'azul');

/** As mesmas cores de --topo em estilo.css. */
export const COR_DO_TOPO = { azul: { claro: '#0f4a96', escuro: '#10294a' }, rosa: { claro: '#fadce7', escuro: '#3f2532' } };

/** A cor da barra do navegador no celular. */
export function corDaBarra(tema: Tema, paleta: Paleta) {
  const cor = COR_DO_TOPO[paleta];
  if (tema !== 'automatico') return cor[tema];
  return [
    { media: '(prefers-color-scheme: light)', color: cor.claro },
    { media: '(prefers-color-scheme: dark)', color: cor.escuro },
  ];
}
