import { useEffect, useRef } from 'react';

/** Quando o formulário some depois de salvar ou excluir, o foco vai para o título, que já diz o que mudou. */
export function useFocoAoSair() {
  const enviou = useRef(false);
  useEffect(() => () => { if (enviou.current) document.querySelector<HTMLElement>('h1')?.focus(); }, []);
  return () => { enviou.current = true; };
}

/** O envio desliga o botão e refaz os campos, e o foco se perde. Volta ao primeiro erro ou ao botão. */
export function useFocoNaVolta(retorno: unknown) {
  const formulario = useRef<HTMLFormElement>(null);
  const inicial = useRef(retorno);
  useEffect(() => {
    if (retorno === inicial.current || document.activeElement !== document.body) return;
    const alvo = formulario.current?.querySelector<HTMLElement>('[aria-invalid]') ?? formulario.current?.querySelector<HTMLElement>('[type=submit]');
    alvo?.focus();
  }, [retorno]);
  return formulario;
}
