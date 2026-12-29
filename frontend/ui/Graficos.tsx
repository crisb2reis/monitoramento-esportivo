import type { ReactNode } from 'react';
import type { Eixo } from '../lib/escala.ts';
import { inteiro } from '../lib/formato.ts';

const ladoDaDica = (i: number, n: number) => (i < n / 4 ? ' comeco' : i >= (n * 3) / 4 ? ' fim' : '');

interface AreaProps {
  eixo: Eixo;
  formatar?: (v: number) => string;
  altura: number;
  descricao: string;
  /** Textos sob o gráfico. `alinhado` centraliza um texto por coluna. */
  rotulos: string[];
  alinhado?: boolean;
  children: ReactNode;
}

function Area({ eixo, formatar = inteiro, altura, descricao, rotulos, alinhado, children }: AreaProps) {
  const y = (v: number) => 100 - ((v - eixo.min) / (eixo.max - eixo.min)) * 100;
  return (
    <figure className="grafico" style={{ margin: 0 }}>
      <figcaption className="so-leitor">{descricao}</figcaption>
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
    </figure>
  );
}

interface LinhasProps extends Omit<AreaProps, 'children'> {
  series: { valores: (number | null)[]; cor: string }[];
  dicas: string[];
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

export function Linhas({ series, dicas, faixa, pontas = true, ...area }: LinhasProps) {
  const { min, max } = area.eixo;
  const n = dicas.length;
  const x = (i: number) => ((i + 0.5) / n) * 100;
  const y = (v: number) => 100 - ((v - min) / (max - min)) * 100;
  return (
    <Area {...area}>
      {faixa && (
        <div style={{ position: 'absolute', left: 0, right: 0, top: `${y(faixa[1])}%`, height: `${y(faixa[0]) - y(faixa[1])}%`, background: '#e3eefb', zIndex: -1 }} />
      )}
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        {series.map((s, k) => (
          <path
            key={k}
            d={caminho(s.valores.map((v, i) => (v === null ? null : [x(i), y(v)])))}
            fill="none"
            stroke={s.cor}
            strokeWidth={2.75}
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

interface ColunasProps extends Omit<AreaProps, 'children'> {
  /** Partes de baixo para cima */
  colunas: { dica: string; partes: { valor: number; cor: string }[] }[];
  largura: string;
}

export function Colunas({ colunas, largura, ...area }: ColunasProps) {
  const n = colunas.length;
  return (
    <Area {...area}>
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
