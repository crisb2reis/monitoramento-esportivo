import type { ReactNode } from 'react';
import { api } from '../lib/api.ts';
import { mudarTema, sair, sincronizarAgora } from '../lib/acoes.ts';
import { diaMes } from '../lib/formato.ts';
import { paletaDe } from '../lib/tema.ts';
import { lerTema } from '../lib/temaSalvo.ts';
import { tentar } from '../lib/tentar.ts';
import { avisoDoGarmin } from './estadoDoGarmin.ts';
import { Fonte } from './Fonte.tsx';
import { Navegacao } from './Navegacao.tsx';
import { EscolhaDoTema } from './EscolhaDoTema.tsx';
import { PaletaEmDia } from './PaletaEmDia.tsx';
import { Sincronizacao } from './Sincronizacao.tsx';
import { Ir } from './Ir.tsx';

interface Props {
  titulo: string;
  sub: string;
  faixa?: ReactNode;
  /** Uma tela do administrador, sem os avisos sobre os dados do Garmin. */
  administracao?: boolean;
  children: ReactNode;
}

export async function Moldura({ titulo, sub, faixa, administracao, children }: Props) {
  // Cada parte do topo aparece sozinha: se uma consulta falhar, as outras e a tela continuam.
  const [eu, assinatura, ...dados] = await Promise.all([tentar(api.eu()), tentar(api.assinatura()), ...(administracao ? [] : [tentar(api.situacaoSeAberta()), tentar(api.garmin()), tentar(api.sincronizacao())] as const)]);
  const [s, garmin, sincronizacao] = dados;
  const tema = await lerTema();
  const aviso = garmin && avisoDoGarmin(garmin);
  return (
    <>
      {eu && <PaletaEmDia paleta={paletaDe(eu.sexo)} />}
      <a className="pular" href="#titulo">Pular o menu</a>
      {aviso && (
        <aside className={aviso.urgente ? 'aviso-garmin urgente' : 'aviso-garmin'} aria-label="Aviso sobre a chave do Garmin">
          <p className="faixa">
            {aviso.texto} <Ir href="/garmin">Trocar a chave</Ir>
          </p>
        </aside>
      )}
      <header className="topo">
        <div className="faixa">
          <div className="barra">
            <Navegacao />
            <div className="conta">
              {!administracao && !s && !assinatura?.bloqueada && <span className="aviso">Origem dos dados não confirmada</span>}
              {s?.ultimo_dia && <span className="aviso">{s.origem === 'ficticio' ? 'Dados fictícios' : `Dados até ${diaMes(s.ultimo_dia)}`}</span>}
              <EscolhaDoTema salvo={tema} acao={mudarTema} />
              {eu?.admin && <Ir className="botao" href="/clientes">Clientes</Ir>}
              {(assinatura?.cobranca || assinatura?.bloqueada) && <Ir className="botao" href="/assinatura">Assinatura</Ir>}
              <Ir className="botao" href="/garmin">Garmin</Ir>
              <Ir className="botao" href="/perfil">Perfil</Ir>
              <form action={sair}>
                <button type="submit" className="botao">Sair</button>
              </form>
            </div>
          </div>
          {sincronizacao && sincronizacao.estado !== 'desconectado' && <Sincronizacao situacao={sincronizacao} acao={sincronizarAgora} />}
          {garmin?.estado === 'desconectado' && s?.ultimo_dia && (
            <p className="sincronizacao">
              <span>
                {s.origem === 'ficticio' ? 'Estes números são um exemplo. Para ver os seus, conecte o Garmin ou envie um treino em Atividades.' : 'O Garmin está desconectado. As telas mostram só os dados já salvos.'}{' '}
                <Ir href="/garmin">Ver como conectar</Ir>
              </span>
            </p>
          )}
          <h1 id="titulo" tabIndex={-1}>{titulo}</h1>
          {!administracao && <Fonte />}
          <p className="sub">{sub}</p>
          {s?.esporte && <p className="aviso">{s.esporte === 'corrida' ? 'O seu plano mostra só a corrida. Os treinos de pedal continuam guardados.' : 'O seu plano mostra só o pedal. Os treinos de corrida continuam guardados.'}</p>}
          {faixa}
        </div>
      </header>
      <main className="faixa conteudo">{children}</main>
    </>
  );
}
