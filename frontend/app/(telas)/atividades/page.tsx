import type { Metadata } from 'next';
import { Bloco, COR, FalhaNoBloco, FiltroModalidade, Legenda, lerFiltro, Minis, NOME, numerosDoTreino, Sinal } from '../../../ui/Basicos.tsx';
import { BarrasH } from '../../../ui/Graficos.tsx';
import { Rolagem } from '../../../ui/Rolagem.tsx';
import { Fonte } from '../../../ui/Fonte.tsx';
import { Mapa } from '../../../ui/Mapa.tsx';
import { Curvas, Medidas, Voltas } from '../../../ui/MedidasDoTreino.tsx';
import { Moldura } from '../../../ui/Moldura.tsx';
import { EnviarTreino } from '../../../ui/EnviarTreino.tsx';
import { Excluir } from '../../../ui/FormulariosDeMetas.tsx';
import { TipoDoTreino } from '../../../ui/TipoDoTreino.tsx';
import { ZONAS } from '../../../ui/zonas.ts';
import { corrigirTipo, enviarTreino, excluirAtividade } from '../../../lib/acoes.ts';
import { comDados } from '../../../ui/Tela.tsx';
import { api } from '../../../lib/api.ts';
import { endereco, parametro, type Busca } from '../../../lib/endereco.ts';
import { esportesDoPlano } from '../../../lib/plano.ts';
import { tentar } from '../../../lib/tentar.ts';
import { duracao, inteiro, km, ou, plural, ritmo, semanaDiaMes, trecho, watts } from '../../../lib/formato.ts';
import type { Detalhe, DetalheCompleto } from '../../../lib/tipos.ts';
import { Ir } from '../../../ui/Ir.tsx';

export const metadata: Metadata = { title: 'Atividades' };

const POR_VEZ = 12;
const MAXIMO = 5000;

function Trechos({ a }: { a: Detalhe }) {
  if (!a.trechos.length || a.trecho_km === null) {
    const falta = a.modalidade === 'corrida'
      ? 'Sem dado de ritmo por quilômetro.'
      : a.potencia === null ? 'Sem dado de potência. Ele exige um medidor de potência na bicicleta.' : 'Sem dado de potência por trecho.';
    return (
      <div>
        <h3>{a.modalidade === 'corrida' ? 'Ritmo por quilômetro' : 'Potência por trecho'}</h3>
        <p>{falta}</p>
      </div>
    );
  }
  const passo = a.trecho_km;
  const min = Math.min(...a.trechos);
  const max = Math.max(...a.trechos);
  const corrida = a.modalidade === 'corrida';
  return (
    <div>
      <h3>{corrida ? 'Ritmo por quilômetro' : `Potência média a cada ${trecho(passo)}`}</h3>
      <div className="trechos"><BarrasH
        itens={a.trechos.map((v, i) => ({
          rotulo: corrida ? `km ${i + 1}` : trecho((i + 1) * passo),
          valor: corrida ? ritmo(v) : watts(v),
          // Corrida: barra maior é mais rápida. Pedal: proporcional aos watts.
          largura: corrida ? 45 + 50 * (max === min ? 1 : (max - v) / (max - min)) : (v / (max || 1)) * 95,
          cor: COR[a.modalidade],
        }))}
      /></div>
    </div>
  );
}

function Zonas({ a }: { a: DetalheCompleto }) {
  const zonas = ZONAS.map((z, i) => ({ ...z, min: a.zonas_min?.[i] ?? 0 })).filter((z) => z.min > 0);
  return (
    <div>
      <h3>Zonas de frequência cardíaca</h3>
      {zonas.length ? (
        <>
          <div className="zonas-barra" aria-hidden="true">
            {zonas.map((z) => (
              <div key={z.nome} className="zona" style={{ flex: `${z.min} 1 0`, background: z.cor }}>
                <div className="dica">{`${z.nome}: ${duracao(z.min)}`}</div>
              </div>
            ))}
          </div>
          <div style={{ marginTop: 10 }}>
            <Legenda itens={zonas.map((z) => [z.cor, `${z.nome.slice(0, 2)}: ${duracao(z.min)}`])} />
          </div>
        </>
      ) : (
        <p>Sem dado de frequência cardíaca.</p>
      )}
    </div>
  );
}

/** O resumo do treino, que cabe ao lado da lista. */
function Painel({ a }: { a: DetalheCompleto }) {
  return (
    <section className="painel" aria-label="Detalhe da atividade" data-detalhe>
      <div className="resumo-do-treino">
        <div>
          <div>
            <h2 style={{ fontSize: 32 }}>{a.nome}</h2>
            <p className="nota">
              {NOME[a.modalidade]}, {semanaDiaMes(a.data)}
            </p>
            {/* Entre os treinos do Garmin, um enviado à mão tem outra fonte. */}
            <Fonte de={a.origem === 'arquivo' ? a.origem : undefined} />
          </div>
          <Minis itens={numerosDoTreino(a)} />
          {/* Com muitos treinos na lista, a análise fica longe daqui. */}
          <p><a href="#analise">Ver gráficos e medidas</a></p>
          <TipoDoTreino key={a.id} a={a} acao={corrigirTipo.bind(null, a.id)} />
          <Zonas a={a} />
        </div>
        <div>
          <div>
            <h3>Percurso</h3>
            {a.percurso.length
              ? <Mapa percurso={a.percurso} descricao={`Percurso de ${a.nome}, ${ou(a.km, km)}`} cor={COR[a.modalidade]} />
              : <p>Sem dado de GPS.</p>}
          </div>
          {a.origem === 'arquivo' && <div><Excluir key={a.id} nome={a.nome} excluir={excluirAtividade.bind(null, a.id)} /></div>}
        </div>
      </div>
    </section>
  );
}

/** O restante do treino, na largura da página. */
function Analise({ a }: { a: DetalheCompleto }) {
  return (
    <section className="secao analise" id="analise" tabIndex={-1} aria-labelledby="titulo-analise">
      <div>
        <h2 id="titulo-analise">Gráficos e medidas</h2>
        <p className="nota">{a.nome}, {semanaDiaMes(a.data)}</p>
      </div>
      <Bloco>{() => Curvas({ a })}</Bloco>
      <Trechos a={a} />
      <Voltas a={a} />
      <Medidas a={a} />
    </section>
  );
}

export default comDados(async function Atividades({ searchParams }: { searchParams: Busca }) {
  const esportes = await esportesDoPlano();
  const filtro = lerFiltro(await parametro(searchParams, 'modalidade'), esportes);
  const modalidade = filtro === 'tudo' ? undefined : filtro;
  const pedido = Number(await parametro(searchParams, 'limite'));
  const limite = Number.isInteger(pedido) && pedido > 0 ? Math.min(pedido, MAXIMO) : POR_VEZ;
  const id = Number(await parametro(searchParams, 'id'));

  const enviado = (await parametro(searchParams, 'enviado')) === 'sim';

  const [lista, situacao] = await Promise.all([api.atividades({ modalidade, limite }), tentar(api.situacao())]);
  let escolhido = Number.isInteger(id) && id > 0 ? id : lista.itens[0]?.id;
  // O detalhe que falha não derruba a lista.
  const detalhe = (n?: number) => (n === undefined ? null : tentar(api.atividade(n)));
  let atual = await detalhe(escolhido);
  if (atual && modalidade && atual.modalidade !== modalidade) {
    // Um endereço com o filtro de uma modalidade e o treino de outra: vale o filtro.
    escolhido = lista.itens[0]?.id;
    atual = await detalhe(escolhido);
  }
  const ir = (p: { id?: number; limite?: number }) =>
    endereco('/atividades', { modalidade, limite: limite === POR_VEZ ? undefined : limite, ...p });

  return (
    <Moldura titulo={`${plural(lista.ultimas_4_semanas, 'treino')} nas últimas 4 semanas`} sub={lista.itens.length ? 'Escolha um treino para ver os detalhes.' : modalidade ? 'Nenhum treino para mostrar com este filtro.' : 'Os treinos aparecem aqui depois da sincronização.'}>
      <div className="lado" style={{ ['--lado' as string]: '320px' }}>
        <div className="secao">
          <FiltroModalidade valor={filtro} rota="/atividades" esportes={esportes} />
          {/* Sempre na página, para o leitor de tela perceber quando o texto muda. */}
          <p role="status" className="certo">{enviado && atual?.origem === 'arquivo' && `Treino enviado: ${atual.nome}, ${semanaDiaMes(atual.data)}.`}</p>
          {/* A chave fecha o formulário depois de um envio. */}
          <details key={enviado ? escolhido : 'enviar'} className="dobra">
            <summary>Enviar arquivo .FIT</summary>
            <EnviarTreino acao={enviarTreino} ficticios={situacao?.origem === 'ficticio'} esportes={esportes} />
          </details>
          {lista.itens.length === 0 && <p>Nenhum treino encontrado.</p>}
          <Rolagem nome="Lista de atividades">
            <table style={{ minWidth: 560 }}>
              <thead>
                <tr>
                  {['Atividade', 'Data', 'Distância', 'Tempo', 'Carga'].map((c) => (
                    <th key={c} scope="col">{c}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {lista.itens.map((a) => (
                  <tr key={a.id} className={a.id === escolhido ? 'escolhida' : undefined}>
                    <th scope="row">
                      <Ir className="abrir" scroll={false} prefetch={false} aria-current={a.id === escolhido ? 'true' : undefined} href={ir({ id: a.id })}>
                        <Sinal de={a.modalidade} />
                        {a.nome}
                      </Ir>
                    </th>
                    <td>{semanaDiaMes(a.data)}</td>
                    <td>{ou(a.km, km)}</td>
                    <td>{duracao(a.minutos)}</td>
                    <td>{ou(a.carga, inteiro)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Rolagem>
          {lista.itens.length > 0 && <p className="nota">Mostrando {lista.itens.length} de {plural(lista.total, 'treino')}.</p>}
          {lista.total > limite && limite < MAXIMO && (
            <div>
              <Ir className="botao" scroll={false} prefetch={false} href={ir({ id: escolhido, limite: limite * 2 })}>Mostrar mais</Ir>
            </div>
          )}
        </div>
        {atual ? <Painel a={atual} /> : escolhido !== undefined && <section className="painel" aria-label="Detalhe da atividade"><FalhaNoBloco /></section>}
      </div>
      {atual && <Analise a={atual} />}
    </Moldura>
  );
});
