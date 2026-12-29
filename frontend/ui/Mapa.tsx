'use client';

import { useState } from 'react';
import { ALTURA, enquadrar, LARGURA } from '../lib/mapa.ts';

const parte = (v: number, total: number) => `${(v / total) * 100}%`;

/** O desenho do percurso não sai do painel. As ruas vêm de fora, então só aparecem a pedido. */
export function Mapa({ percurso, descricao, cor }: { percurso: [number, number][]; descricao: string; cor: string }) {
  const [comRuas, mostrarRuas] = useState(false);
  // O percurso em que alguma rua falhou. Trocar de treino limpa o aviso.
  const [falhouEm, avisarFalha] = useState<typeof percurso | null>(null);
  const { linha, ruas } = enquadrar(percurso);
  const d = `M${linha.map((p) => p.map((v) => Math.round(v * 10) / 10).join(' ')).join('L')}`;
  const [inicio, fim] = [linha[0], linha[linha.length - 1]];
  return (
    <div className="percurso">
      <div className={comRuas ? 'mapa com-ruas' : 'mapa'} style={{ aspectRatio: `${LARGURA} / ${ALTURA}` }}>
        {comRuas && ruas.map((r) => (
          // O OpenStreetMap exige saber de que site vem o pedido. "origin" manda só o endereço do painel, sem a página.
          // eslint-disable-next-line @next/next/no-img-element
          <img key={`${r.z}/${r.x}/${r.y}`} src={`https://tile.openstreetmap.org/${r.z}/${r.x}/${r.y}.png`} alt="" referrerPolicy="origin" onError={() => avisarFalha(percurso)}
            style={{ left: parte(r.esquerda, LARGURA), top: parte(r.topo, ALTURA), width: parte(256, LARGURA) }} />
        ))}
        <svg viewBox={`0 0 ${LARGURA} ${ALTURA}`} role="img" aria-label={descricao}>
          <path className="contorno" d={d} />
          <path d={d} stroke={cor} />
          <circle className="fim" cx={fim[0]} cy={fim[1]} r="9" />
          <circle className="inicio" cx={inicio[0]} cy={inicio[1]} r="5" />
        </svg>
        {comRuas && <a className="credito" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© colaboradores do OpenStreetMap</a>}
      </div>
      <div className="legenda" aria-hidden="true">
        <span><i className="cor inicio" />Início</span>
        <span><i className="cor fim" />Fim</span>
      </div>
      <button type="button" className="botao" onClick={() => { mostrarRuas(!comRuas); avisarFalha(null); }}>{comRuas ? 'Esconder ruas' : 'Mostrar ruas'}</button>
      <p className="nota">As ruas vêm do OpenStreetMap, que fica sabendo a região do mapa. O percurso não é enviado.</p>
      <p role="status">{comRuas && falhouEm === percurso && 'Algumas ruas não carregaram. Confira a internet e tente de novo.'}</p>
    </div>
  );
}
