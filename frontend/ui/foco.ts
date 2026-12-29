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
    const form = formulario.current;
    const ativo = document.activeElement;
    // Se a pessoa já foi para outro lugar, o foco é dela.
    if (retorno === inicial.current || !form || (ativo !== document.body && !form.contains(ativo))) return;
    const errado = form.querySelector<HTMLElement>('[aria-invalid]');
    // O Safari só tira o foco do botão desligado um instante depois, então ele pode ainda estar aqui.
    if (errado) errado.focus();
    else if (ativo === document.body || ativo?.matches('[type=submit]')) form.querySelector<HTMLElement>('[type=submit]')?.focus();
  }, [retorno]);
  return formulario;
}
