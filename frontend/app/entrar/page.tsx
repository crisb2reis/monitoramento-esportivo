import type { Metadata } from 'next';
import localFont from 'next/font/local';
import { redirect } from 'next/navigation';
import type { ReactNode } from 'react';
import { entrar } from '../../lib/acoes.ts';
import { api } from '../../lib/api.ts';
import { endereco, parametro, type Busca } from '../../lib/endereco.ts';
import { escala } from '../../lib/escala.ts';
import { duracao, esforco, horas, plural, reais, ritmo, watts } from '../../lib/formato.ts';
import { textoDoAviso } from '../../lib/google.ts';
import { DIAS_DE_TESTE, economia, PLANOS } from '../../lib/planos.ts';
import { Legenda, Minis, Numero } from '../../ui/Basicos.tsx';
import { EntrarComGoogle } from '../../ui/EntrarComGoogle.tsx';
import { FormularioDeAcesso } from '../../ui/FormularioDeAcesso.tsx';
import { BarrasH, Colunas, Linhas } from '../../ui/Graficos.tsx';
import { Hipnograma } from '../../ui/Hipnograma.tsx';
import { Paisagem } from '../../ui/Paisagem.tsx';
import { ZONAS } from '../../ui/zonas.ts';
import { MARCAS, NOITE, PERCURSO, POTENCIA, RITMOS, SEMANAS, ZONAS_MIN } from './exemplos.ts';
import './entrar.css';

export const metadata: Metadata = {
  title: { absolute: 'Monitoramento esportivo: sono, treino e evolução em um só painel' },
  description: 'Painel para quem corre e pedala com um relógio Garmin: sono, recuperação, carga de treino, recordes e metas.',
};

// swap, e não optional: quem chega aqui está na primeira visita, e as linhas do título têm altura fixa.
const inclinada = localFont({
  variable: '--fonte-inclinada',
  display: 'swap',
  src: '../../node_modules/@fontsource/barlow-condensed/files/barlow-condensed-latin-800-italic.woff2',
});

const REPOSITORIO = 'https://github.com/crisb2reis/monitoramento-esportivo';

/** Um pedaço de tela com números inventados. Para o leitor de tela, é uma imagem com descrição. */
function Exemplo({ descricao, className = '', children }: { descricao: string; className?: string; children: ReactNode }) {
  return (
    <figure className={`exemplo ${className}`}>
      <div role="img" aria-label={`Exemplo: ${descricao}`}>{children}</div>
      <figcaption>Exemplo com dados inventados</figcaption>
    </figure>
  );
}

function AoAcordar() {
  return (
    <section className="ao-acordar" id="ao-acordar">
      <div className="faixa">
        <div className="chamada">
          <h2>Ao acordar</h2>
          <p>Veja como foi a noite antes de calçar o tênis. As fases do sono, o HRV e a frequência de repouso aparecem ao lado do que é normal para você.</p>
        </div>
        <Exemplo descricao="uma noite de sono dividida em fases, com pontuação 86, HRV de 61 ms, 47 batimentos em repouso e Body Battery em 88.">
          <Hipnograma noite={NOITE} />
          <div className="numeros">
            <Numero rotulo="Pontuação do sono" valor="86" unidade="de 100" obs="média de 14 noites: 79" />
            <Numero rotulo="HRV noturno" valor="61" unidade="ms" obs="sua faixa: 52 a 66 ms" />
            <Numero rotulo="FC de repouso" valor="47" unidade="bpm" obs="média de 7 dias: 49 bpm" />
            <Numero rotulo="Body Battery" valor="88" unidade="de 100" obs="ao acordar" />
          </div>
        </Exemplo>
      </div>
    </section>
  );
}

function NoTreino() {
  const [min, max] = [Math.min(...RITMOS), Math.max(...RITMOS)];
  return (
    <section className="faixa momento">
      <div className="chamada">
        <h2>No treino</h2>
        <p>Reveja o caminho, o ritmo de cada quilômetro e quanto tempo você passou em cada zona. E ponha dois longões de corrida lado a lado para ver o que mudou.</p>
      </div>
      <Exemplo className="painel" descricao="uma corrida de 10 km em 54 minutos, com o percurso, as zonas cardíacas e o ritmo, que vai de 5:41 no primeiro quilômetro a 4:58 no último.">
        <div className="no-treino">
          <div className="lado-do-mapa">
            <svg className="volta" viewBox="0 0 400 300">
              <path className="contorno" d={PERCURSO} />
              <path d={PERCURSO} />
            </svg>
            <Minis itens={[['Distância', '10,0 km'], ['Tempo', '54 min'], ['Ritmo médio', '5:25 /km'], ['FC média', '152 bpm']]} />
            <div>
              <div className="zonas-barra">
                {ZONAS.map((z, i) => <div key={z.nome} className="zona" style={{ flex: `${ZONAS_MIN[i]} 1 0`, background: z.cor }} />)}
              </div>
              <Legenda itens={ZONAS.map((z, i) => [z.cor, `${z.nome.slice(0, 2)}: ${duracao(ZONAS_MIN[i])}`])} />
            </div>
          </div>
          <div className="ritmos">
            <BarrasH itens={RITMOS.map((v, i) => ({ rotulo: `km ${i + 1}`, valor: ritmo(v), largura: 45 + (50 * (max - v)) / (max - min), cor: 'var(--corrida)' }))} />
          </div>
        </div>
      </Exemplo>
    </section>
  );
}

function NaSemana() {
  return (
    <section className="na-semana">
      <div className="faixa momento">
        <div className="chamada">
          <h2>Na semana</h2>
          <p>Corrida e pedal somados no mesmo lugar. O painel compara os últimos 7 dias com os últimos 42 e mostra quando a carga está subindo além do seu costume.</p>
        </div>
        <Exemplo descricao="horas de corrida e de pedal em 12 semanas, de 3 h 57 min na primeira a 7 h 19 min na última.">
          <Legenda itens={[['var(--pedal)', 'Pedal, em cima'], ['var(--corrida)', 'Corrida, embaixo']]} />
          <Colunas
            semTabela
            descricao="Horas de treino por semana"
            eixo={escala([0, ...SEMANAS.map(([c, p]) => c + p)], 120)}
            formatar={horas}
            altura={300}
            largura="min(56px, 76%)"
            rotulos={[`há ${plural(SEMANAS.length, 'semana')}`, 'última semana']}
            colunas={SEMANAS.map(([c, p]) => ({ dica: `Corrida: ${duracao(c)}\nPedal: ${duracao(p)}`, partes: [{ valor: c, cor: 'var(--corrida)' }, { valor: p, cor: 'var(--pedal)' }] }))}
          />
        </Exemplo>
      </div>
    </section>
  );
}

function NoAno() {
  return (
    <section className="faixa momento">
      <div className="chamada">
        <h2>No ano</h2>
        <p>Seus melhores tempos saem de qualquer trecho dos seus treinos, sem precisar de prova. Cadastre a próxima largada e as metas do ano e acompanhe quanto falta.</p>
      </div>
      <div className="grade" style={{ ['--min' as string]: '420px' }}>
        <Exemplo descricao="melhores tempos na corrida: 1 km em 4:21, 5 km em 23:48, 10 km em 49:52 e 15 km em 1:17:10, todos melhores que a marca anterior.">
          <h3>Melhores tempos na corrida</h3>
          <ul className="marcas">
            {MARCAS.map(([distancia, atual, anterior]) => (
              <li key={distancia}>
                <span>{distancia}</span>
                <strong>{atual}</strong>
                <span className="antes">antes {anterior}</span>
              </li>
            ))}
          </ul>
        </Exemplo>
        <Exemplo descricao="curva de potência no pedal, com 248 W em 20 minutos, 20 W acima dos 90 dias anteriores.">
          <h3>Maior potência média no pedal, em watts</h3>
          <Linhas
            semTabela
            descricao="Maior potência média por duração do esforço"
            eixo={escala([0, ...POTENCIA.flatMap(([, a, b]) => [a, b])], 200)}
            altura={230}
            pontas={false}
            alinhado
            rotulos={POTENCIA.map(([s]) => esforco(s))}
            series={[
              { valores: POTENCIA.map((p) => p[2]), cor: 'var(--referencia)', tracejada: true },
              { valores: POTENCIA.map((p) => p[1]), cor: 'var(--pedal)' },
            ]}
            dicas={POTENCIA.map(([s, a, b]) => `${esforco(s)}\nÚltimos 90 dias: ${watts(a)}\nAnteriores: ${watts(b)}`)}
          />
          <Legenda traco itens={[['var(--pedal)', 'Últimos 90 dias'], ['var(--referencia)', '90 dias anteriores', 'tracejado']]} />
        </Exemplo>
      </div>
    </section>
  );
}

function Planos({ aberto, cobranca }: { aberto: boolean; cobranca: boolean }) {
  return (
    <section className="planos" id="planos">
      <div className="faixa momento">
        <div className="chamada">
          <h2>Planos</h2>
          <p>Comece com {DIAS_DE_TESTE} dias grátis e depois escolha um plano. O que muda entre eles é o número de esportes e a forma de pagar.</p>
        </div>
        {aberto && cobranca
          ? <p>Para assinar, entre no painel, abra <strong>Assinatura</strong> no topo e pague por Pix ou cartão de crédito.</p>
          : <p><strong>{aberto ? 'As assinaturas pagas ainda não abriram' : 'O cadastro ainda não abriu'}</strong>{aberto ? ', mas o teste grátis já está valendo.' : '. Falta o administrador ligar a conta dele ao Google.'}</p>}
        <ul className="precos">
          <li>
            <h3>Teste</h3>
            <p className="preco"><strong>Grátis</strong> <span>por {DIAS_DE_TESTE} dias</span></p>
            <p>Para conhecer o painel antes de escolher um plano.</p>
            {aberto && <a className="botao cheio" href="#entrar">Começar o teste grátis</a>}
          </li>
          {PLANOS.map((plano) => (
            <li key={plano.codigo}>
              <h3>{plano.nome}</h3>
              <p className="preco"><strong>{reais(plano.centavos)}</strong> <span>por {plano.periodo}</span></p>
              <p>{plano.esportes === 1 ? 'Corrida ou pedal: você escolhe qual acompanhar.' : 'Corrida e pedal, somados no mesmo painel.'}</p>
              {economia(plano) && <p className="economia">{economia(plano)} a menos que 12 meses do plano mensal.</p>}
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

function Comecar({ aberto }: { aberto: boolean }) {
  return (
    <section className="instalar" id="comecar">
      <div className="faixa">
        <div className="chamada">
          <h2>Comece agora</h2>
          <p>Os seus treinos ficam separados dos de outras contas, sem anúncios nem rastreamento, e você pode baixar ou apagar tudo quando quiser.</p>
        </div>
        <ol className="etapas">
          <li><h3>Entre com o Google</h3><p>A conta é criada na hora, com {DIAS_DE_TESTE} dias grátis e sem pedir cartão.</p></li>
          <li><h3>Conheça as telas</h3><p>O painel pode começar com dados de exemplo, que dão lugar aos seus.</p></li>
          <li><h3>Traga os seus treinos</h3><p>Envie o arquivo .fit de um treino ou conecte o seu relógio Garmin.</p></li>
        </ol>
        <div className="convites">
          {aberto && <a className="botao destaque" href="#entrar">Criar a minha conta</a>}
          <a className="botao contorno" href={`${REPOSITORIO}#como-rodar`}>Ver como instalar no seu computador</a>
        </div>
      </div>
    </section>
  );
}

export default async function Entrar({ searchParams }: { searchParams: Busca }) {
  const [conta, aviso] = [await api.conta(), await parametro(searchParams, 'aviso')];
  if (!conta.configurada) redirect(endereco('/configurar', { aviso }));
  return (
    <div className={`vitrine ${inclinada.variable}`}>
      <a className="pular" href="#entrar">Ir para a entrada</a>
      <header className="faixa barra">
        <p className="marca">Monitoramento esportivo</p>
        <a className="botao contorno" href="#planos">Planos</a>
      </header>
      <main>
        <div className="abertura">
          <div className="faixa primeira-dobra">
            <div className="promessa">
              <h1>
                <span>Seu corpo fala.</span> <span>Treine ouvindo.</span>
              </h1>
              <p>Sono, recuperação, corridas e pedais do seu relógio Garmin em um só painel, para você saber como está antes de sair e o quanto evoluiu depois.</p>
              <a className="botao destaque" href="#ao-acordar">Ver o que ele mostra</a>
            </div>
            <section className="painel" id="entrar" tabIndex={-1} aria-labelledby="titulo-entrar">
              <h2 id="titulo-entrar">Entrar no painel</h2>
              {conta.com_senha && !conta.cadastro_aberto ? (
                <>
                  <p>{conta.google ? 'O painel agora usa a conta Google. Entre com a senha uma última vez para ligar a sua.' : 'O painel agora usa a conta Google, mas ela ainda não foi configurada aqui. Por enquanto, entre com a senha.'}</p>
                  <p role="alert" className="erro">{textoDoAviso(aviso)}</p>
                  <FormularioDeAcesso acao={entrar} />
                </>
              ) : (
                <>
                  {conta.com_senha && (
                    <details className="dobra">
                      <summary>Recebeu uma senha provisória? Entre por aqui primeiro</summary>
                      <FormularioDeAcesso acao={entrar} />
                    </details>
                  )}
                  <p>Primeira vez aqui? A conta é criada na hora, com {DIAS_DE_TESTE} dias grátis.</p>
                  <EntrarComGoogle configurado={conta.google} aviso={textoDoAviso(aviso)} />
                  <p className="nota">O painel guarda o seu e-mail para identificar a conta. Quem administra vê o e-mail e o plano na lista de clientes, e não os treinos.</p>
                </>
              )}
            </section>
          </div>
          <Paisagem />
        </div>
        <AoAcordar />
        <NoTreino />
        <NaSemana />
        <NoAno />
        <Planos aberto={conta.cadastro_aberto} cobranca={conta.cobranca} />
        <Comecar aberto={conta.cadastro_aberto} />
      </main>
      <footer className="rodape">
        <p className="faixa">Não é um produto da Garmin nem tem o apoio dela.</p>
      </footer>
    </div>
  );
}
