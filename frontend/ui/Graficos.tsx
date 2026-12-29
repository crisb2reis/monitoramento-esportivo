import type { ReactNode } from 'react';
import type { Eixo } from '../lib/escala.ts';
import { inteiro } from '../lib/formato.ts';
import { Rolagem } from './Rolagem.tsx';

const ladoDaDica = (i: number, n: number) => (i < n / 4 ? ' comeco' : i >= (n * 3) / 4 ? ' fim' : '');

interface AreaProps {
  eixo: Eixo;
  formatar?: (v: number) => string;
  altura: number;
  descricao: string;
  /** Textos sob o gráfico. `alinhado` centraliza um texto por coluna. */
  rotulos: string[];
  alinhado?: boolean;
  /** Um texto por ponto: a primeira linha diz qual é, e as outras trazem os valores. */
  dicas: string[];
  /** O que a primeira linha de cada dica é, para o título da tabela. */
  coluna?: string;
  /** Quando a tela já mostra uma tabela com os mesmos valores. */
  semTabela?: boolean;
  children: ReactNode;
}

/** Os mesmos valores do gráfico, para quem usa teclado, toque ou leitor de tela. */
export function EmTabela({ descricao, coluna, dicas }: { descricao: string; coluna: string; dicas: string[] }) {
  const linhas = dicas.map((d) => d.split('\n').map((l, i) => (i === 0 || !l.includes(': ') ? ['Valor', l] : [l.slice(0, l.indexOf(': ')), l.slice(l.indexOf(': ') + 2)])));
  if (!linhas.length) return null;
  return (
    <details className="dobra em-tabela">
      <summary>Ver em tabela<span className="so-leitor">: {descricao}</span></summary>
      <Rolagem nome={descricao}>
        <table>
          <thead>
            <tr>
              <th scope="col">{coluna}</th>
              {linhas[0].slice(1).map(([nome]) => <th key={nome} scope="col">{nome}</th>)}
            </tr>
          </thead>
          <tbody>
            {linhas.map(([[, primeira], ...valores]) => (
              <tr key={primeira}>
                <th scope="row">{primeira}</th>
                {valores.map(([nome, valor]) => <td key={nome}>{valor}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </Rolagem>
    </details>
  );
}

function Area({ eixo, formatar = inteiro, altura, descricao, rotulos, alinhado, dicas, coluna = 'Data', semTabela, children }: AreaProps) {
  const y = (v: number) => 100 - ((v - eixo.min) / (eixo.max - eixo.min)) * 100;
  return (
    <figure style={{ margin: 0 }}>
      <figcaption className="so-leitor">{descricao}</figcaption>
      <div className="grafico" aria-hidden="true">
        <div className="area" style={{ height: altura }}>
          {eixo.marcas.map((m) => (
            <div className="guia" key={m} style={{ top: `${y(m)}%` }}>
              <span>{formatar(m)}</span>
            </div>
          ))}
          {children}
        </div>
        <div className={alinhado ? 'eixo igual' : 'eixo'}>
          {rotulos.map((r, i) => (
            <span key={i}>{r}</span>
          ))}
        </div>
      </div>
      {!semTabela && <EmTabela descricao={descricao} coluna={coluna} dicas={dicas} />}
    </figure>
  );
}

interface LinhasProps extends Omit<AreaProps, 'children'> {
  /** Com duas linhas, uma é tracejada, para não depender da cor. */
  series: { valores: (number | null)[]; cor: string; tracejada?: boolean }[];
  faixa?: [number, number];
  pontas?: boolean;
}

/** Linha que se interrompe onde não há dado. Um ponto isolado vira um traço mínimo, para continuar visível. */
function caminho(pontos: ([number, number] | null)[]): string {
  return pontos
    .map((p, i) => {
      if (!p) return '';
      const xy = p.map((v) => Math.round(v * 100) / 100).join(' ');
      return pontos[i - 1] ? `L${xy}` : `M${xy}L${xy}`;
    })
    .join('');
}

export function Linhas({ series, faixa, pontas = true, ...area }: LinhasProps) {
  const { min, max } = area.eixo;
  const { dicas } = area;
  const n = dicas.length;
  const x = (i: number) => ((i + 0.5) / n) * 100;
  const y = (v: number) => 100 - ((v - min) / (max - min)) * 100;
  return (
    <Area {...area}>
      {faixa && (
        <div style={{ position: 'absolute', left: 0, right: 0, top: `${y(faixa[1])}%`, height: `${y(faixa[0]) - y(faixa[1])}%`, background: 'var(--faixa-pessoal)', zIndex: -1 }} />
      )}
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        {series.map((s, k) => (
          <path
            key={k}
            d={caminho(s.valores.map((v, i) => (v === null ? null : [x(i), y(v)])))}
            fill="none"
            stroke={s.cor}
            strokeWidth={2.75}
            strokeDasharray={s.tracejada ? '7 6' : undefined}
            strokeLinejoin="round"
            strokeLinecap="round"
            vectorEffect="non-scaling-stroke"
          />
        ))}
      </svg>
      {pontas &&
        series.map((s, k) => {
          const i = s.valores.findLastIndex((v) => v !== null);
          return i < 0 ? null : <div key={k} className="ponta" style={{ left: `${x(i)}%`, top: `${y(s.valores[i]!)}%`, background: s.cor }} />;
        })}
      <div className="colunas">
        {dicas.map((d, i) => (
          <div key={i} className={'coluna' + ladoDaDica(i, n)}>
            <div className="dica">{d}</div>
          </div>
        ))}
      </div>
    </Area>
  );
}

interface ColunasProps extends Omit<AreaProps, 'children' | 'dicas'> {
  /** Partes de baixo para cima */
  colunas: { dica: string; partes: { valor: number; cor: string }[] }[];
  largura: string;
}

export function Colunas({ colunas, largura, ...area }: ColunasProps) {
  const n = colunas.length;
  return (
    <Area {...area} dicas={colunas.map((c) => c.dica)}>
      <div className="colunas">
        {colunas.map((c, i) => {
          const partes = c.partes.filter((p) => p.valor > 0).reverse();
          return (
            <div key={i} className={'coluna' + ladoDaDica(i, n)}>
              <div className="dica">{c.dica}</div>
              {partes.map((p, k) => (
                <div key={k} style={{ width: largura, height: `${(p.valor / area.eixo.max) * 100}%`, background: p.cor, borderRadius: k === 0 ? '4px 4px 0 0' : 0 }} />
              ))}
            </div>
          );
        })}
      </div>
    </Area>
  );
}

export function BarrasH({ itens, folgada }: { itens: { rotulo: string; valor: string; largura: number; cor: string; chave?: number }[]; folgada?: boolean }) {
  return (
    <div className={folgada ? 'barras folgada' : 'barras'}>
      {itens.map((b) => (
        <div className="barra-h" key={b.chave ?? b.rotulo}>
          <span>{b.rotulo}</span>
          <div>
            <i style={{ width: `${b.largura}%`, background: b.cor }} />
          </div>
          <span>{b.valor}</span>
        </div>
      ))}
    </div>
  );
}
