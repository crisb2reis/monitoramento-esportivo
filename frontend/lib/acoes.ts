'use server';

import { redirect } from 'next/navigation';
import { enviar } from './api.ts';
import type { components } from './contrato';
import { apagarToken, guardarToken } from './sessao.ts';

type Acesso = components['schemas']['Acesso'];
export interface Estado {
  erro: string;
  usuario: string;
}

const SEM_RESPOSTA = 'O servidor de dados não respondeu. Tente de novo em instantes.';
const texto = (f: FormData, nome: string) => String(f.get(nome) ?? '');

async function pedirAcesso(rota: string, usuario: string, senha: string, erros: Record<number, string>): Promise<Estado> {
  let r: Response;
  try {
    r = await enviar('POST', rota, { usuario, senha });
  } catch {
    return { erro: SEM_RESPOSTA, usuario };
  }
  if (!r.ok) return { erro: erros[r.status] ?? SEM_RESPOSTA, usuario };
  const acesso: Acesso = await r.json();
  await guardarToken(acesso.token, acesso.expira_em);
  redirect('/');
}

export async function entrar(_: Estado, dados: FormData): Promise<Estado> {
  const incorretos = 'Usuário ou senha incorretos.';
  return pedirAcesso('/api/sessoes', texto(dados, 'usuario'), texto(dados, 'senha'), {
    401: incorretos,
    422: incorretos,
    429: 'Foram muitas tentativas. Espere 15 minutos e tente de novo.',
  });
}

export async function criarConta(_: Estado, dados: FormData): Promise<Estado> {
  const usuario = texto(dados, 'usuario');
  const senha = texto(dados, 'senha');
  if (senha !== texto(dados, 'repetir')) return { erro: 'As senhas não são iguais.', usuario };
  return pedirAcesso('/api/conta', usuario, senha, {
    409: 'Este painel já tem uma conta. Entre com ela.',
    422: 'Informe um usuário de até 60 caracteres e uma senha de 10 a 128 caracteres.',
  });
}

export async function sair() {
  // Se o backend não confirmar, o erro aparece: não dizemos que saiu com a sessão ainda aberta.
  const r = await enviar('DELETE', '/api/sessoes/atual');
  if (!r.ok && r.status !== 401) throw new Error(`O backend respondeu ${r.status} ao sair`);
  await apagarToken();
  redirect('/entrar');
}
