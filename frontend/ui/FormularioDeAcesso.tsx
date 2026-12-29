'use client';

import { useActionState } from 'react';
import type { Estado } from '../lib/acoes.ts';
import { useFocoNaVolta } from './foco.ts';

interface Props {
  acao: (estado: Estado, dados: FormData) => Promise<Estado>;
  botao: string;
  /** Mostra as regras da senha e o campo para repeti-la */
  novaConta?: boolean;
}

export function FormularioDeAcesso({ acao, botao, novaConta = false }: Props) {
  const [estado, enviar, enviando] = useActionState(acao, { erro: '', usuario: '' });
  const formulario = useFocoNaVolta(estado);
  const senha = novaConta
    ? { autoComplete: 'new-password', minLength: 10, maxLength: 128 }
    : { autoComplete: 'current-password' };
  return (
    <form ref={formulario} action={enviar} className="acesso">
      <label>
        Usuário
        <input name="usuario" required maxLength={60} autoComplete="username" autoCapitalize="none" spellCheck={false} defaultValue={estado.usuario} />
      </label>
      <label>
        Senha
        <input name="senha" type="password" required aria-describedby={novaConta ? 'regra-senha' : undefined} {...senha} />
      </label>
      {novaConta && (
        <>
          <p id="regra-senha" className="nota">Use pelo menos 10 caracteres.</p>
          <label>
            Repita a senha
            <input name="repetir" type="password" required {...senha} />
          </label>
        </>
      )}
      <p role="alert" className="erro">{estado.erro}</p>
      <button type="submit" className="botao cheio" disabled={enviando}>{enviando ? 'Aguarde' : botao}</button>
    </form>
  );
}
