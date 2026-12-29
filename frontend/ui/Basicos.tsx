import type { ReactNode } from 'react';
import Link from 'next/link';
import { endereco } from '../lib/endereco.ts';
import { decimal, duracao, ou, ritmo } from '../lib/formato.ts';
import type { Modalidade, Resumo } from '../lib/tipos.ts';

export const COR: Record<Modalidade, string> = { corrida: 'var(--corrida)', pedal: 'var(--pedal)' };
export const NOME: Record<Modalidade, string> = { corrida: 'Corrida', pedal: 'Pedal' };

export function Numero({ rotulo, valor, unidade, obs }: { rotulo: string; valor: ReactNode; unidade?: string; obs: string }) {
  return (
    <div className="numero">
      <div className="rotulo">{rotulo}</div>
      <div className="valor">
        {valor}
        {unidade && <small> {unidade}</small>}
      </div>
      <div className="obs">{obs}</div>
    </div>
  );
}

export function Minis({ itens }: { itens: [string, ReactNode][] }) {
  return (
    <div className="minis">
      {itens.map(([rotulo, valor]) => (
        <div className="mini" key={rotulo}>
          <div className="rotulo">{rotulo}</div>
          <div className="valor">{valor}</div>
        </div>
      ))}
    </div>
  );
}

export function Secao({ titulo, nota, children }: { titulo: string; nota?: string; children: ReactNode }) {
  return (
    <section className="secao">
      <div>
        <h2>{titulo}</h2>
        {nota && <p className="nota">{nota}</p>}
      </div>
      {children}
    </section>
  );
}

export type Filtro = 'tudo' | Modalidade;
export const lerFiltro = (v?: string): Filtro => (v === 'corrida' || v === 'pedal' ? v : 'tudo');

/** Botões que mudam o endereço, para o filtro sobreviver a recarregar e compartilhar. */
export function FiltroModalidade({ valor, rota }: { valor: Filtro; rota: string }) {
  const opcoes: [Filtro, string][] = [['tudo', 'Tudo'], ['corrida', 'Corrida'], ['pedal', 'Pedal']];
  return (
    <nav className="filtro" aria-label="Modalidade">
      {opcoes.map(([f, nome]) => (
        <Link key={f} className="botao" scroll={false} aria-current={f === valor ? 'true' : undefined} href={endereco(rota, { modalidade: f === 'tudo' ? undefined : f })}>
          {nome}
        </Link>
      ))}
    </nav>
  );
}

/** Os números principais de um treino, iguais em todas as telas. */
export const numerosDoTreino = (a: Resumo): [string, string][] => [
  ['Distância', `${decimal(a.km)} km`],
  ['Tempo', duracao(a.minutos)],
  a.modalidade === 'corrida'
    ? ['Ritmo médio', ou(a.ritmo_s_km, (v) => `${ritmo(v)} /km`)]
    : ['Velocidade', ou(a.velocidade_kmh, (v) => `${decimal(v)} km/h`)],
  ['FC média', ou(a.fc_media, (v) => `${v} bpm`)],
  ['Carga', ou(a.carga, (v) => String(Math.round(v)))],
  ...(a.modalidade === 'pedal' ? ([['Potência', ou(a.potencia, (v) => `${v} W`)]] as [string, string][]) : []),
];

export function Legenda({ itens, traco }: { itens: [string, string][]; traco?: boolean }) {
  return (
    <div className="legenda">
      {itens.map(([cor, nome]) => (
        <span key={nome}>
          <i className={traco ? 'cor traco' : 'cor'} style={{ background: cor }} />
          {nome}
        </span>
      ))}
    </div>
  );
}
