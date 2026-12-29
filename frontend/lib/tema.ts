export const TEMAS = ['automatico', 'claro', 'escuro'] as const;
export type Tema = (typeof TEMAS)[number];

/** Sem escolha, ou com um valor desconhecido, vale o tema do aparelho. */
export const lerOpcao = (v?: string): Tema => TEMAS.find((t) => t === v) ?? 'automatico';

/** A mesma cor de --topo em estilo.css, para a barra do navegador no celular. */
export const COR_DO_TOPO = { claro: '#0f4a96', escuro: '#10294a' };
