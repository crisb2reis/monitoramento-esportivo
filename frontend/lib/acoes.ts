'use server';

import { revalidatePath } from 'next/cache';
import { redirect } from 'next/navigation';
import { api, enviar, enviarArquivo } from './api.ts';
import type { components } from './contrato';
import { lerNumero, lerTempo, recusarArquivo } from './entrada.ts';
import { OPCOES } from './planos.ts';
import { apagarToken, guardarToken } from './sessao.ts';
import { guardarTema } from './temaSalvo.ts';
import { lerOpcao } from './tema.ts';
import type { Importados, LeituraDaPlanilha } from './tipos.ts';

type Acesso = components['schemas']['Acesso'];
export interface Estado {
  erro: string;
  usuario: string;
}

const SEM_RESPOSTA = 'O servidor de dados não respondeu. Tente de novo em instantes.';

/** A sessão ou o plano podem ter acabado com a página aberta. */
function conferirAcesso(r: Response) {
  if (r.status === 401) redirect('/entrar');
  if (r.status === 402) redirect('/assinatura');
}

const texto = (f: FormData, nome: string) => String(f.get(nome) ?? '');

/** Só para contas criadas antes da entrada com o Google. */
export async function entrar(_: Estado, dados: FormData): Promise<Estado> {
  const usuario = texto(dados, 'usuario');
  let r: Response;
  try {
    r = await enviar('POST', '/api/sessoes', { usuario, senha: texto(dados, 'senha') });
  } catch {
    return { erro: SEM_RESPOSTA, usuario };
  }
  if (r.status === 401 || r.status === 422) return { erro: 'Usuário ou senha incorretos.', usuario };
  if (r.status === 429) return { erro: 'Foram muitas tentativas. Espere 15 minutos e tente de novo.', usuario };
  if (r.status === 423) return { erro: 'O acesso desta conta está suspenso. Fale com o administrador do painel.', usuario };
  if (!r.ok) return { erro: SEM_RESPOSTA, usuario };
  const acesso: Acesso = await r.json();
  await guardarToken(acesso.token, acesso.expira_em);
  // Sem o cliente do Google no .env, a senha continua abrindo o painel: ninguém fica trancado do lado de fora.
  redirect((await api.conta()).google ? '/ligar' : '/');
}

export async function sair() {
  // Se o backend não confirmar, o erro aparece: não dizemos que saiu com a sessão ainda aberta.
  const r = await enviar('DELETE', '/api/sessoes/atual');
  if (!r.ok && r.status !== 401) throw new Error(`O backend respondeu ${r.status} ao sair`);
  await apagarToken();
  redirect('/entrar');
}

export async function mudarTema(tema: string) {
  await guardarTema(lerOpcao(tema));
}

/** As cores mudam junto, porque o layout é refeito. */
export async function salvarPerfil(dados: FormData): Promise<RetornoDoCadastro> {
  const v = digitado(dados, ['sexo']);
  const falhou = (geral: string) => ({ erros: { geral }, valores: v, certo: false });
  let r: Response;
  try {
    r = await enviar('PUT', '/api/eu', { sexo: v.sexo || null });
  } catch {
    return falhou(SEM_RESPOSTA);
  }
  conferirAcesso(r);
  if (!r.ok) return falhou('Não deu para salvar. Tente de novo.');
  revalidatePath('/', 'layout');
  return { erros: {}, valores: {}, certo: true };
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
  conferirAcesso(r);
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
  conferirAcesso(r);
  revalidatePath('/', 'layout');
  return r.ok ? '' : 'Não deu para sincronizar. Confira a conexão com o Garmin.';
}

/** Sem tipo, volta a valer a regra do painel. Devolve o erro, ou vazio se deu certo. */
export async function corrigirTipo(id: number, dados: FormData): Promise<string> {
  let r: Response;
  try {
    r = await enviar('PUT', `/api/atividades/${Number(id)}/tipo`, { tipo: texto(dados, 'tipo') || null });
  } catch {
    return SEM_RESPOSTA;
  }
  conferirAcesso(r);
  revalidatePath('/', 'layout');
  return r.ok ? '' : 'Não deu para salvar o tipo. Recarregue a página e tente de novo.';
}

/** Envia o arquivo .FIT de um treino e abre o detalhe dele. Só volta quando dá errado. */
export async function enviarTreino(_: Retorno, dados: FormData): Promise<Retorno> {
  const arquivo = dados.get('arquivo');
  const recusa = recusarArquivo(arquivo instanceof File ? arquivo : null);
  if (recusa) return { erro: recusa, certo: '' };
  let r: Response;
  try {
    r = await enviarArquivo('/api/atividades/arquivo', arquivo as File);
  } catch {
    return { erro: SEM_RESPOSTA, certo: '' };
  }
  conferirAcesso(r);
  if (!r.ok) {
    // O backend explica o que há de errado com o arquivo.
    const { detail } = await r.json().catch(() => ({}));
    return { erro: typeof detail === 'string' ? `${detail}.` : SEM_RESPOSTA, certo: '' };
  }
  const { id }: components['schemas']['Enviada'] = await r.json();
  revalidatePath('/', 'layout');
  redirect(`/atividades?id=${id}&enviado=sim`);
}

/** Só os treinos enviados por arquivo. Devolve o erro, ou volta para a lista. */
export async function excluirAtividade(id: number): Promise<string> {
  let r: Response;
  try {
    r = await enviar('DELETE', `/api/atividades/${Number(id)}`);
  } catch {
    return SEM_RESPOSTA;
  }
  conferirAcesso(r);
  if (!r.ok && r.status !== 404) return 'Não deu para excluir. Recarregue a página e tente de novo.';
  revalidatePath('/', 'layout');
  redirect('/atividades');
}

export interface RetornoDoCadastro {
  /** Um erro por campo. O campo "geral" vale para o formulário todo. */
  erros: Record<string, string>;
  /** O que foi digitado, para não se perder depois de um erro. */
  valores: Record<string, string>;
  certo: boolean;
}

async function cadastrar(rota: 'metas/provas' | 'metas/anuais' | 'planilha/treinos', id: number | null, corpo: object, valores: Record<string, string>): Promise<RetornoDoCadastro> {
  const falhou = (erros: Record<string, string>) => ({ erros, valores, certo: false });
  let r: Response;
  try {
    r = await enviar(id === null ? 'POST' : 'PUT', `/api/${rota}${id === null ? '' : `/${Number(id)}`}`, corpo);
  } catch {
    return falhou({ geral: SEM_RESPOSTA });
  }
  conferirAcesso(r);
  if (!r.ok) {
    // O backend explica cada campo recusado.
    const { detail } = await r.json().catch(() => ({}));
    if (r.status === 404) return falhou({ geral: 'Este cadastro não existe mais. Recarregue a página.' });
    const porCampo = detail && typeof detail === 'object' && !Array.isArray(detail);
    return falhou(porCampo ? detail : { geral: 'Não deu para salvar. Confira os campos e tente de novo.' });
  }
  revalidatePath(`/${rota.split('/')[0]}`);
  return { erros: {}, valores: {}, certo: true };
}

const digitado = (dados: FormData, campos: string[]) => Object.fromEntries(campos.map((c) => [c, texto(dados, c)]));

export async function salvarProva(id: number | null, dados: FormData): Promise<RetornoDoCadastro> {
  const v = digitado(dados, ['nome', 'data', 'distancia', 'tempo']);
  const [km, tempo] = [lerNumero(v.distancia), lerTempo(v.tempo)];
  const erros = {
    ...(v.nome.trim() ? {} : { nome: 'Escreva o nome da prova' }),
    ...(/^\d{4}-\d{2}-\d{2}$/.test(v.data) ? {} : { data: 'Escolha a data da prova' }),
    ...(km === null ? { distancia: 'Escreva a distância em km, como 21,1' } : {}),
    ...(tempo === null ? { tempo: 'Escreva como 1:45:00 ou 50:00' } : {}),
  };
  if (km === null || tempo === null || Object.keys(erros).length) return { erros, valores: v, certo: false };
  return cadastrar('metas/provas', id, { nome: v.nome, data: v.data, distancia_m: Math.round(km * 1000), tempo_desejado_s: tempo }, v);
}

export async function salvarMeta(id: number | null, dados: FormData): Promise<RetornoDoCadastro> {
  const v = digitado(dados, ['medida', 'ano', 'alvo', 'sono_minimo']);
  const sono = v.medida === 'noites_de_sono';
  const [alvo, horas] = [lerNumero(v.alvo), sono ? lerNumero(v.sono_minimo) : null];
  const erros = {
    ...(alvo === null || (sono && !Number.isInteger(alvo)) ? { alvo: sono ? 'Escreva o número de noites, como 200' : 'Escreva a distância em km, como 1200' } : {}),
    ...(sono && horas === null ? { sono_minimo: 'Escreva as horas, como 7 ou 7,5' } : {}),
  };
  if (alvo === null || Object.keys(erros).length) return { erros, valores: v, certo: false };
  const corpo = { ano: Number(v.ano), medida: v.medida, alvo: sono ? alvo : Math.round(alvo * 1000), sono_minimo_s: horas === null ? null : Math.round(horas * 3600) };
  return cadastrar('metas/anuais', id, corpo, v);
}

/** Devolve o erro, ou vazio se deu certo. */
export async function excluirCadastro(rota: 'provas' | 'anuais', id: number): Promise<string> {
  let r: Response;
  try {
    r = await enviar('DELETE', `/api/metas/${rota === 'provas' ? 'provas' : 'anuais'}/${Number(id)}`);
  } catch {
    return SEM_RESPOSTA;
  }
  conferirAcesso(r);
  // Quem já foi excluído em outra janela também some da tela.
  revalidatePath('/metas');
  return r.ok || r.status === 404 ? '' : 'Não deu para excluir. Tente de novo.';
}

export async function salvarTreino(id: number | null, dados: FormData): Promise<RetornoDoCadastro> {
  const v = digitado(dados, ['data', 'modalidade', 'nome', 'distancia', 'duracao', 'observacoes', 'semanas']);
  const opcional = (t: string) => (t.trim() ? lerNumero(t) : undefined);
  const [km, minutos, semanas] = [opcional(v.distancia), opcional(v.duracao), id === null ? lerNumero(v.semanas) : 1];
  const erros = {
    ...(/^\d{4}-\d{2}-\d{2}$/.test(v.data) ? {} : { data: 'Escolha a data do treino' }),
    ...(km === null ? { distancia: 'Escreva a distância em km, como 10,5' } : {}),
    ...(minutos === null ? { duracao: 'Escreva a duração em minutos, como 50' } : {}),
    ...(semanas === null || !Number.isInteger(semanas) ? { semanas: 'Escreva o número de semanas, como 4' } : {}),
  };
  if (Object.keys(erros).length) return { erros, valores: v, certo: false };
  const corpo = {
    data: v.data, modalidade: v.modalidade, nome: v.nome, observacoes: v.observacoes,
    distancia_m: km == null ? null : Math.round(km * 1000), duracao_s: minutos == null ? null : Math.round(minutos * 60),
    ...(id === null ? { semanas } : {}),
  };
  return cadastrar('planilha/treinos', id, corpo, v);
}

/** Sem id, exclui a planilha inteira. Devolve o erro, ou vazio se deu certo. */
export async function excluirTreino(id: number | null): Promise<string> {
  let r: Response;
  try {
    r = await enviar('DELETE', id === null ? '/api/planilha' : `/api/planilha/treinos/${Number(id)}`);
  } catch {
    return SEM_RESPOSTA;
  }
  conferirAcesso(r);
  revalidatePath('/planilha');
  return r.ok || r.status === 404 ? '' : 'Não deu para excluir. Tente de novo.';
}

type Resultado<T> = { erro: string; valor: null } | { erro: ''; valor: T };

async function pedirPlanilha<T>(rota: string, corpo: object | Uint8Array<ArrayBuffer>): Promise<Resultado<T>> {
  const falhou = (erro: string): Resultado<T> => ({ erro, valor: null });
  let r: Response;
  try {
    r = await enviar('POST', rota, corpo, 30_000);
  } catch {
    return falhou(SEM_RESPOSTA);
  }
  conferirAcesso(r);
  if (r.ok) return { erro: '', valor: await r.json() };
  // O backend explica por que recusou o arquivo.
  const { detail } = await r.json().catch(() => ({}));
  // Um texto, ou um motivo por campo. O plano pode ter mudado depois da prévia.
  const motivo = typeof detail === 'string' ? detail : detail?.modalidade;
  return falhou(typeof motivo === 'string' ? `${motivo}.` : 'Não deu para importar. Confira o arquivo e tente de novo.');
}

/** Lê o arquivo e devolve a prévia. Nada é gravado. */
export async function lerPlanilha(dados: FormData): Promise<Resultado<LeituraDaPlanilha>> {
  const arquivo = dados.get('arquivo');
  if (!(arquivo instanceof File) || !arquivo.size) return { erro: 'Escolha um arquivo que não esteja vazio.', valor: null };
  return pedirPlanilha('/api/planilha/leitura', new Uint8Array(await arquivo.arrayBuffer()));
}

export async function importarPlanilha(treinos: LeituraDaPlanilha['treinos'], substituir: boolean): Promise<Resultado<Importados>> {
  const r = await pedirPlanilha<Importados>('/api/planilha/importar', { treinos, substituir });
  revalidatePath('/planilha');
  return r;
}

/** Cria a cobrança e leva a pessoa ao Mercado Pago. Só volta quando dá errado. */
export async function pagar(_: Retorno, dados: FormData): Promise<Retorno> {
  const opcao = OPCOES.find((o) => o.valor === texto(dados, 'opcao'));
  if (!opcao) return { erro: 'Escolha um plano.', certo: '' };
  let r: Response;
  try {
    r = await enviar('POST', '/api/pagamentos', { plano: opcao.codigo, modalidade: opcao.valor.split(':')[1] ?? null });
  } catch {
    return { erro: SEM_RESPOSTA, certo: '' };
  }
  conferirAcesso(r);
  if (!r.ok) {
    const { detail } = await r.json().catch(() => ({}));
    return { erro: typeof detail === 'string' ? `${detail}. Nada foi cobrado.` : SEM_RESPOSTA, certo: '' };
  }
  const { endereco }: components['schemas']['Endereco'] = await r.json();
  redirect(endereco);
}

/** Pergunta ao Mercado Pago pelos pagamentos em aberto. Devolve se ele respondeu. */
export async function conferirPagamentos(): Promise<boolean> {
  try {
    return (await enviar('POST', '/api/pagamentos/conferir', undefined, 20_000)).ok;
  } catch {
    return false;
  }
}

/** Apaga tudo da pessoa, inclusive a conta. Sem nenhuma conta, o painel volta à configuração inicial. */
export async function apagarTudo(_: Retorno, dados: FormData): Promise<Retorno> {
  const confirmacao = texto(dados, 'confirmacao').trim().toUpperCase();
  if (confirmacao !== 'APAGAR TUDO') return { erro: 'Escreva APAGAR TUDO para confirmar. Nada foi apagado.', certo: '' };
  let r: Response;
  try {
    r = await enviar('DELETE', '/api/dados', { confirmacao }, 60_000);
  } catch {
    return { erro: SEM_RESPOSTA, certo: '' };
  }
  conferirAcesso(r);
  if (r.status === 409) return { erro: 'O painel ainda tem clientes, e a conta do administrador é a última a sair. Nada foi apagado.', certo: '' };
  if (!r.ok) return { erro: SEM_RESPOSTA, certo: '' };
  await apagarToken();
  redirect('/configurar');
}

/** Só o administrador. O backend confere, porque uma ação pode ser chamada por qualquer pessoa que entrou. */
export async function salvarPlano(id: number, dados: FormData): Promise<RetornoDoCadastro> {
  const v = digitado(dados, ['plano', 'modalidade', 'situacao', 'valida_ate']);
  const corpo = { plano: v.plano || null, modalidade: v.plano === 'um_esporte' ? v.modalidade : null, situacao: v.situacao || 'ativa', valida_ate: v.valida_ate || null };
  const falhou = (erros: Record<string, string>) => ({ erros, valores: v, certo: false });
  let r: Response;
  try {
    r = await enviar('PUT', `/api/admin/clientes/${Number(id)}/assinatura`, corpo);
  } catch {
    return falhou({ geral: SEM_RESPOSTA });
  }
  conferirAcesso(r);
  if (r.status === 404) return falhou({ geral: 'Esta conta não existe mais.' });
  if (!r.ok) {
    const { detail } = await r.json().catch(() => ({}));
    const porCampo = detail && typeof detail === 'object' && !Array.isArray(detail);
    return falhou(porCampo ? detail : { geral: 'Não deu para salvar. Confira os campos e tente de novo.' });
  }
  revalidatePath('/clientes', 'layout');
  return { erros: {}, valores: {}, certo: true };
}

export async function mudarAcesso(id: number, suspender: boolean, _: Retorno, dados: FormData): Promise<Retorno> {
  const rota = `/api/admin/clientes/${Number(id)}/suspensao`;
  let r: Response;
  try {
    r = suspender ? await enviar('POST', rota, { motivo: texto(dados, 'motivo') }) : await enviar('DELETE', rota);
  } catch {
    return { erro: SEM_RESPOSTA, certo: '' };
  }
  conferirAcesso(r);
  if (!r.ok) return { erro: 'Não deu para mudar o acesso. Recarregue a página e tente de novo.', certo: '' };
  revalidatePath('/clientes', 'layout');
  return { erro: '', certo: '' };
}
