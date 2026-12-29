import type { ReactNode } from 'react';
import Link from 'next/link';
import { api } from '../lib/api.ts';
import { sair, sincronizarAgora } from '../lib/acoes.ts';
import { diaMes, ou } from '../lib/formato.ts';
import { avisoDoGarmin } from './estadoDoGarmin.ts';
import { Navegacao } from './Navegacao.tsx';
import { Sincronizacao } from './Sincronizacao.tsx';

interface Props {
  titulo: string;
  sub: string;
  faixa?: ReactNode;
  children: ReactNode;
}

export async function Moldura({ titulo, sub, faixa, children }: Props) {
  const [s, garmin, sincronizacao] = await Promise.all([api.situacao(), api.garmin(), api.sincronizacao()]);
  const aviso = avisoDoGarmin(garmin);
  return (
    <>
      {aviso && (
        <aside className={aviso.urgente ? 'aviso-garmin urgente' : 'aviso-garmin'} aria-label="Aviso sobre a chave do Garmin">
          <p className="faixa">
            {aviso.texto} <Link href="/garmin">Trocar a chave</Link>
          </p>
        </aside>
      )}
      <header className="topo">
        <div className="faixa">
          <div className="barra">
            <Navegacao />
            <div className="conta">
              <span className="aviso">{s.origem === 'ficticio' ? 'Dados fictícios' : `Dados até ${ou(s.ultimo_dia, diaMes)}`}</span>
              <Link className="botao" href="/garmin">Garmin</Link>
              <form action={sair}>
                <button type="submit" className="botao">Sair</button>
              </form>
            </div>
          </div>
          {sincronizacao.estado !== 'desconectado' && <Sincronizacao situacao={sincronizacao} acao={sincronizarAgora} />}
          <h1>{titulo}</h1>
          <p className="sub">{sub}</p>
          {faixa}
        </div>
      </header>
      <main className="faixa conteudo">{children}</main>
    </>
  );
}
