'use client';

import { useActionState } from 'react';
import type { Estado } from '../lib/acoes.ts';
import { useFocoNaVolta } from './foco.ts';

/** Só para contas criadas antes da entrada com o Google. Some depois que a conta é ligada. */
export function FormularioDeAcesso({ acao }: { acao: (estado: Estado, dados: FormData) => Promise<Estado> }) {
  const [estado, enviar, enviando] = useActionState(acao, { erro: '', usuario: '' });
  const formulario = useFocoNaVolta(estado);
  return (
    <form ref={formulario} action={enviar} className="acesso">
      <label>
        Usuário
        <input name="usuario" required maxLength={60} autoComplete="username" autoCapitalize="none" spellCheck={false} defaultValue={estado.usuario} />
      </label>
      <label>
        Senha
        <input name="senha" type="password" required autoComplete="current-password" />
      </label>
      <p role="alert" className="erro">{estado.erro}</p>
      <button type="submit" className="botao cheio" disabled={enviando}>{enviando ? 'Aguarde' : 'Entrar com a senha'}</button>
    </form>
  );
}
