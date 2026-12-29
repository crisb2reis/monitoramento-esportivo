'use server';

import { revalidatePath } from 'next/cache';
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

export interface Retorno {
  erro: string;
  certo: string;
  /** Devolvido depois de um erro, para não precisar digitar de novo. A chave nunca volta. */
  venceEm?: string;
}

// O teste da chave faz dois pedidos ao Garmin. Cada um espera até 15 s para conectar e 15 s pela resposta.
const LIMITE_DO_TESTE_MS = 65_000;

async function mudarGarmin(metodo: 'POST' | 'DELETE', rota: string, corpo?: object): Promise<string | null> {
  let r: Response;
  try {
    r = await enviar(metodo, rota, corpo, LIMITE_DO_TESTE_MS);
  } catch {
    return SEM_RESPOSTA;
  }
  if (r.status === 401) redirect('/entrar');
  if (r.status === 422) return 'Confira a chave e a data. O vencimento precisa estar entre hoje e daqui a 1 ano.';
  if (!r.ok) {
    // Nestes casos o backend já explica em linguagem simples.
    const { detail } = await r.json().catch(() => ({}));
    return typeof detail === 'string' ? `${detail}.` : SEM_RESPOSTA;
  }
  revalidatePath('/', 'layout');
  return null;
}

export async function salvarChave(_: Retorno, dados: FormData): Promise<Retorno> {
  const venceEm = texto(dados, 'vence_em');
  const erro = await mudarGarmin('POST', '/api/garmin', { chave: texto(dados, 'chave'), vence_em: venceEm });
  return erro ? { erro, certo: '', venceEm } : { erro: '', certo: 'A chave funcionou e foi salva.' };
}

export async function desconectarGarmin(_: Retorno, dados: FormData): Promise<Retorno> {
  const apagar = texto(dados, 'dados') === 'apagar';
  if (apagar && !dados.has('confirmo')) return { erro: 'Marque a confirmação para apagar os dados.', certo: '' };
  const erro = await mudarGarmin('DELETE', `/api/garmin?dados=${apagar ? 'apagar' : 'manter'}`);
  return { erro: erro ?? '', certo: '' };
}

/** Só faz o pedido. Quem busca os dados é outro processo. Devolve o erro, ou vazio se deu certo. */
export async function sincronizarAgora(): Promise<string> {
  let r: Response;
  try {
    r = await enviar('POST', '/api/sincronizacao');
  } catch {
    return SEM_RESPOSTA;
  }
  if (r.status === 401) redirect('/entrar');
  revalidatePath('/', 'layout');
  return r.ok ? '' : 'Não deu para sincronizar. Confira a conexão com o Garmin.';
}

/** Sem tipo, volta a valer a regra do painel. Devolve o erro, ou vazio se deu certo. */
export async function corrigirTipo(id: number, _: string, dados: FormData): Promise<string> {
  let r: Response;
  try {
    r = await enviar('PUT', `/api/atividades/${Number(id)}/tipo`, { tipo: texto(dados, 'tipo') || null });
  } catch {
    return SEM_RESPOSTA;
  }
  if (r.status === 401) redirect('/entrar');
  revalidatePath('/', 'layout');
  return r.ok ? '' : 'Não deu para salvar o tipo. Recarregue a página e tente de novo.';
}
