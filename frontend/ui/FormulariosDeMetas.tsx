'use client';

import { useActionState, useId, useState, type InputHTMLAttributes, type ReactNode } from 'react';
import type { RetornoDoCadastro } from '../lib/acoes.ts';
import type { Modalidade } from '../lib/tipos.ts';
import { useFocoAoSair, useFocoNaVolta } from './foco.ts';

export type Salvar = (dados: FormData) => Promise<RetornoDoCadastro>;
type Envio = { retorno: RetornoDoCadastro | null; vez: number };
export type Valores = Record<string, string>;

export function Campo({ rotulo, erro, ajuda, ...input }: { rotulo: string; erro?: string; ajuda?: string } & InputHTMLAttributes<HTMLInputElement>) {
  const id = useId();
  return (
    <div className="campo-texto">
      <label htmlFor={id}>{rotulo}</label>
      <input id={id} aria-invalid={erro ? true : undefined} aria-describedby={`${id}-ajuda`} {...input} />
      <p id={`${id}-ajuda`} className={erro ? 'erro' : 'nota'}>{erro ?? ajuda}</p>
    </div>
  );
}

export function Escolha({ rotulo, name, inicial, erro, opcoes, aoMudar }: {
  rotulo: string;
  name: string;
  inicial: string;
  erro?: string;
  opcoes: string[][];
  aoMudar?: (valor: string) => void;
}) {
  const id = useId();
  return (
    <div className="campo-texto">
      <label htmlFor={id}>{rotulo}</label>
      {/* defaultValue: com value, a limpeza do formulário voltaria para a primeira opção. */}
      <select id={id} name={name} defaultValue={inicial} onChange={(e) => aoMudar?.(e.target.value)} aria-invalid={erro ? true : undefined} aria-describedby={`${id}-ajuda`}>
        {opcoes.map(([valor, nome]) => <option key={valor} value={valor}>{nome}</option>)}
      </select>
      <p id={`${id}-ajuda`} className="erro">{erro}</p>
    </div>
  );
}

export function Formulario({ salvar, iniciais, botao, children }: {
  salvar: Salvar;
  iniciais: Valores;
  botao: string;
  children: (v: Valores, erros: Record<string, string>) => ReactNode;
}) {
  const [{ retorno, vez }, enviar, enviando] = useActionState<Envio, FormData>(
    async (antes, dados) => ({ retorno: await salvar(dados), vez: antes.vez + 1 }),
    { retorno: null, vez: 0 },
  );
  const aoEnviar = useFocoAoSair();
  const formulario = useFocoNaVolta(retorno);
  const erros = retorno?.erros ?? {};
  const quantos = Object.keys(erros).length;
  return (
    <form ref={formulario} action={enviar} onSubmit={aoEnviar} className="acesso" noValidate>
      {/* A chave refaz os campos com o que foi digitado, porque o React limpa o formulário a cada envio. */}
      <div key={vez} className="acesso">{children(quantos ? { ...iniciais, ...retorno!.valores } : iniciais, erros)}</div>
      <p role="alert" className="erro">{erros.geral ?? (quantos ? 'Confira os campos marcados.' : '')}</p>
      <p role="status" className="certo">{retorno?.certo && !enviando && 'Salvo.'}</p>
      <button type="submit" className="botao cheio" disabled={enviando}>{enviando ? 'Salvando' : botao}</button>
    </form>
  );
}

export function FormularioDaProva({ salvar, iniciais, botao }: { salvar: Salvar; iniciais: Valores; botao: string }) {
  return (
    <Formulario salvar={salvar} iniciais={iniciais} botao={botao}>
      {(v, erros) => (
        <>
          <Campo rotulo="Nome da prova" name="nome" defaultValue={v.nome} erro={erros.nome} maxLength={80} autoComplete="off" />
          <Campo rotulo="Data" name="data" type="date" defaultValue={v.data} erro={erros.data} />
          <Campo rotulo="Distância em km" name="distancia" inputMode="decimal" defaultValue={v.distancia} erro={erros.distancia} ajuda="Meia maratona: 21,1. Maratona: 42,2" autoComplete="off" />
          <Campo rotulo="Tempo desejado" name="tempo" defaultValue={v.tempo} erro={erros.tempo} ajuda="Horas, minutos e segundos, como 1:45:00" autoComplete="off" />
        </>
      )}
    </Formulario>
  );
}

const MEDIDAS: [string, string][] = [['distancia_corrida', 'Distância na corrida'], ['distancia_pedal', 'Distância no pedal'], ['noites_de_sono', 'Noites bem dormidas']];

function CamposDaMeta({ v, erros, anos, esportes }: { v: Valores; erros: Record<string, string>; anos: number[]; esportes: Modalidade[] }) {
  const [medida, setMedida] = useState(v.medida);
  const sono = medida === 'noites_de_sono';
  return (
    <>
      <Escolha rotulo="O que acompanhar" name="medida" inicial={v.medida} erro={erros.medida} opcoes={MEDIDAS.filter(([m]) => m === 'noites_de_sono' || esportes.some((e) => m === `distancia_${e}`))} aoMudar={setMedida} />
      <Escolha rotulo="Ano" name="ano" inicial={v.ano} erro={erros.ano} opcoes={anos.map((a) => [String(a), String(a)])} />
      <Campo rotulo={sono ? 'Quantas noites no ano' : 'Distância no ano, em km'} name="alvo" inputMode={sono ? 'numeric' : 'decimal'} defaultValue={v.alvo} erro={erros.alvo} autoComplete="off" />
      {sono && <Campo rotulo="Mínimo de sono por noite, em horas" name="sono_minimo" inputMode="decimal" defaultValue={v.sono_minimo} erro={erros.sono_minimo} ajuda="Só contam as noites com pelo menos esse tempo" autoComplete="off" />}
    </>
  );
}

export function FormularioDaMeta({ salvar, iniciais, anos, botao, esportes }: { salvar: Salvar; iniciais: Valores; anos: number[]; botao: string; esportes: Modalidade[] }) {
  return (
    <Formulario salvar={salvar} iniciais={iniciais} botao={botao}>
      {(v, erros) => <CamposDaMeta v={v} erros={erros} anos={anos} esportes={esportes} />}
    </Formulario>
  );
}

/** Pede uma confirmação antes, porque não dá para desfazer. */
export function Excluir({ nome, excluir }: { nome: string; excluir: () => Promise<string> }) {
  const pergunta = useId();
  const [certeza, setCerteza] = useState<boolean | null>(null);
  const [retorno, enviar, enviando] = useActionState(async () => ({ erro: await excluir() }), { erro: '' });
  const aoEnviar = useFocoAoSair();
  const formulario = useFocoNaVolta(retorno);
  if (!certeza) return <button type="button" className="botao" autoFocus={certeza === false} onClick={() => setCerteza(true)}>Excluir</button>;
  return (
    <form ref={formulario} action={enviar} onSubmit={aoEnviar} className="acesso">
      <p id={pergunta}>Excluir “{nome}”? Isso não pode ser desfeito.</p>
      <p role="alert" className="erro">{retorno.erro}</p>
      <button type="submit" className="botao perigo" disabled={enviando}>Sim, excluir</button>
      <button type="button" className="botao" autoFocus aria-describedby={pergunta} onClick={() => setCerteza(false)}>Cancelar</button>
    </form>
  );
}
