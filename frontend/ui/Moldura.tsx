import type { ReactNode } from 'react';
import { api } from '../lib/api.ts';
import { sair } from '../lib/acoes.ts';
import { diaMes, ou } from '../lib/formato.ts';
import { Navegacao } from './Navegacao.tsx';

interface Props {
  titulo: string;
  sub: string;
  faixa?: ReactNode;
  children: ReactNode;
}

export async function Moldura({ titulo, sub, faixa, children }: Props) {
  const s = await api.situacao();
  return (
    <>
      <header className="topo">
        <div className="faixa">
          <div className="barra">
            <Navegacao />
            <div className="conta">
              <span className="aviso">{s.origem === 'ficticio' ? 'Dados fictícios' : `Dados até ${ou(s.ultimo_dia, diaMes)}`}</span>
              <form action={sair}>
                <button type="submit" className="botao">Sair</button>
              </form>
            </div>
          </div>
          <h1>{titulo}</h1>
          <p className="sub">{sub}</p>
          {faixa}
        </div>
      </header>
      <main className="faixa conteudo">{children}</main>
    </>
  );
}
