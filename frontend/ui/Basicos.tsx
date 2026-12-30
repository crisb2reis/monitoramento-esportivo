import type { ReactNode } from 'react';
import { unstable_rethrow } from 'next/navigation';
import { endereco } from '../lib/endereco.ts';
import { bpm, duracao, inteiro, km, kmh, ou, ritmoPorKm, SEM_DADO, watts } from '../lib/formato.ts';
import type { Modalidade, Resumo } from '../lib/tipos.ts';
import { Ir } from './Ir.tsx';

export const COR: Record<Modalidade, string> = { corrida: 'var(--corrida)', pedal: 'var(--pedal)' };
export const NOME: Record<Modalidade, string> = { corrida: 'Corrida', pedal: 'Pedal' };

/** Quadrado na corrida e círculo no pedal, para não depender da cor. */
export const Sinal = ({ de }: { de: Modalidade }) => (
  <>
    <i className={`cor ${de}`} style={{ background: COR[de] }} />
    <span className="so-leitor">{NOME[de]}: </span>
  </>
);

export function Numero({ rotulo, valor, unidade, obs }: { rotulo: string; valor: ReactNode; unidade?: string; obs: string }) {
  return (
    <div className="numero">
      <div className="rotulo">{rotulo}</div>
      <div className="valor">
        {valor}
        {unidade && valor !== SEM_DADO && <small> {unidade}</small>}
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

/** Monta o bloco. Um dado inesperado mostra o aviso só aqui, e o restante da tela continua. */
function montar(conteudo: () => ReactNode): ReactNode {
  try {
    return conteudo();
  } catch (erro) {
    unstable_rethrow(erro);
    console.error(erro);
    return <FalhaNoBloco />;
  }
}

/** Uma parte da tela fora de uma Secao, como o gráfico do topo. */
export const Bloco = ({ children }: { children: () => ReactNode }) => montar(children);

export const FalhaNoBloco = () => <p role="alert">Não deu para mostrar esta parte. Recarregue a página para tentar de novo.</p>;

export function Secao({ titulo, nota, children }: { titulo: string; nota?: string; children: ReactNode | (() => ReactNode) }) {
  return (
    <section className="secao">
      <div>
        <h2>{titulo}</h2>
        {nota && <p className="nota">{nota}</p>}
      </div>
      {typeof children === 'function' ? montar(children) : children}
    </section>
  );
}

export type Filtro = 'tudo' | Modalidade;
/** Com um esporte só no plano, não há o que filtrar. */
export const lerFiltro = (v: string | undefined, esportes: Modalidade[]): Filtro => (esportes.length > 1 && (v === 'corrida' || v === 'pedal') ? v : 'tudo');

/** Botões que mudam o endereço, para o filtro sobreviver a recarregar e compartilhar. */
export function FiltroModalidade({ valor, rota, esportes }: { valor: Filtro; rota: string; esportes: Modalidade[] }) {
  if (esportes.length === 1) return null;
  const opcoes: [Filtro, string][] = [['tudo', 'Tudo'], ['corrida', 'Corrida'], ['pedal', 'Pedal']];
  return (
    <nav className="filtro" aria-label="Modalidade">
      {opcoes.map(([f, nome]) => (
        <Ir key={f} className="botao" scroll={false} aria-current={f === valor ? 'true' : undefined} href={endereco(rota, { modalidade: f === 'tudo' ? undefined : f })}>
          {nome}
        </Ir>
      ))}
    </nav>
  );
}

/** Os números principais de um treino, iguais em todas as telas. */
export const numerosDoTreino = (a: Resumo): [string, string][] => [
  ['Distância', ou(a.km, km)],
  ['Tempo', duracao(a.minutos)],
  a.modalidade === 'corrida'
    ? ['Ritmo médio', ou(a.ritmo_s_km, ritmoPorKm)]
    : ['Velocidade', ou(a.velocidade_kmh, kmh)],
  ['FC média', ou(a.fc_media, bpm)],
  ['Carga', ou(a.carga, inteiro)],
  ...(a.modalidade === 'pedal' ? ([['Potência', ou(a.potencia, watts)]] as [string, string][]) : []),
];

export function Legenda({ itens, traco }: { itens: [cor: string, nome: string, forma?: 'tracejado' | 'pedal'][]; traco?: boolean }) {
  return (
    <div className="legenda">
      {itens.map(([cor, nome, forma]) => (
        <span key={nome}>
          <i className={`cor${traco ? ' traco' : ''} ${forma ?? ''}`} style={{ background: cor, color: cor }} />
          {nome}
        </span>
      ))}
    </div>
  );
}
