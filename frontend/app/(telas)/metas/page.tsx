import type { Metadata } from 'next';
import type { ReactNode } from 'react';
import { Bloco, Legenda, Numero, Secao } from '../../../ui/Basicos.tsx';
import { Excluir, FormularioDaMeta, FormularioDaProva, type Valores } from '../../../ui/FormulariosDeMetas.tsx';
import { BarrasH, Linhas } from '../../../ui/Graficos.tsx';
import { Ir } from '../../../ui/Ir.tsx';
import { Moldura } from '../../../ui/Moldura.tsx';
import { comDados } from '../../../ui/Tela.tsx';
import { excluirCadastro, salvarMeta, salvarProva } from '../../../lib/acoes.ts';
import { api } from '../../../lib/api.ts';
import { esportesDoPlano } from '../../../lib/plano.ts';
import { escala } from '../../../lib/escala.ts';
import { diaMes, diaMesAno, duracao, inteiro, km, mesCurto, numeroDigitavel, plural, ritmoPorKm, SEM_DADO, tempo } from '../../../lib/formato.ts';
import type { Meta, Metas, Modalidade, Prova } from '../../../lib/tipos.ts';

export const metadata: Metadata = { title: 'Metas' };

const NOME_DA_META: Record<Meta['medida'], string> = {
  distancia_corrida: 'Corrida',
  distancia_pedal: 'Pedal',
  noites_de_sono: 'Noites bem dormidas',
};
const ESTADO: Record<Meta['estado'], string> = {
  futura: 'Ainda não começou',
  em_andamento: 'Em andamento',
  atingida: 'Meta atingida',
  encerrada: 'O ano acabou sem atingir a meta',
};

const quando = (p: Prova) => (p.dias_restantes === 0 ? 'é hoje' : p.dias_restantes === 1 ? 'é amanhã' : `em ${plural(p.dias_restantes, 'dia')}`);
const comparar = (d: number) => (d === 0 ? 'igual à meta' : `${tempo(Math.abs(d))} ${d > 0 ? 'acima' : 'abaixo'} da meta`);
const quantia = (m: Meta, valor: number) => (m.medida === 'noites_de_sono' ? plural(valor, 'noite') : km(valor / 1000));

function titulo({ ano, metas }: Metas, temCorrida: boolean, proxima?: Prova): string {
  if (proxima) {
    const estimativa = proxima.diferenca_s === null ? '' : `, com estimativa ${comparar(proxima.diferenca_s)}`;
    return `${proxima.nome} ${quando(proxima)}${estimativa}`;
  }
  const doAno = metas.filter((m) => m.ano === ano);
  if (doAno.length) return `${plural(doAno.filter((m) => m.estado === 'atingida').length, 'meta atingida', 'metas atingidas')} de ${doAno.length} em ${ano}`;
  return metas.length ? `Nenhuma meta para ${ano}` : `Cadastre a sua primeira ${temCorrida ? 'prova ou ' : ''}meta`;
}

const valoresDaProva = (p: Prova): Valores => ({
  nome: p.nome, data: p.data, distancia: numeroDigitavel(p.distancia_m / 1000), tempo: tempo(p.tempo_desejado_s),
});
const valoresDaMeta = (m: Meta): Valores => ({
  medida: m.medida, ano: String(m.ano),
  alvo: numeroDigitavel(m.medida === 'noites_de_sono' ? m.alvo : m.alvo / 1000),
  sono_minimo: m.sono_minimo_s === null ? '' : numeroDigitavel(m.sono_minimo_s / 3600),
});

function Dobra({ nome, children }: { nome: string; children: ReactNode }) {
  return (
    <details className="dobra">
      <summary>{nome}</summary>
      {children}
    </details>
  );
}

const EditarProva = ({ p }: { p: Prova }) => (
  <Dobra nome={`Editar ou excluir ${p.nome}`}>
    <FormularioDaProva salvar={salvarProva.bind(null, p.id)} iniciais={valoresDaProva(p)} botao="Salvar mudanças" />
    <Excluir nome={p.nome} excluir={excluirCadastro.bind(null, 'provas', p.id)} />
  </Dobra>
);

function NumerosDaProva({ p, base }: { p: Prova; base: Metas['base'] }) {
  return (
    <div className="numeros">
      <Numero rotulo="Meta" valor={tempo(p.tempo_desejado_s)} obs={`${ritmoPorKm(p.ritmo_s_km)} em ${km(p.distancia_m / 1000)}`} />
      <Numero
        rotulo="Estimativa do painel"
        valor={p.estimativa_s === null ? SEM_DADO : tempo(p.estimativa_s)}
        obs={base ? `pelos 10 km de ${diaMes(base.data)}, em ${tempo(base.tempo_10km_s)}` : 'precisa de 10 km contínuos neste mês ou no anterior'}
      />
      <Numero rotulo="Diferença" valor={p.diferenca_s === null ? SEM_DADO : tempo(Math.abs(p.diferenca_s))} obs={p.diferenca_s === null ? 'sem estimativa' : p.diferenca_s === 0 ? 'igual à meta' : p.diferenca_s > 0 ? 'acima da meta' : 'abaixo da meta'} />
      <Numero rotulo="Faltam" valor={inteiro(p.dias_restantes)} unidade={p.dias_restantes === 1 ? 'dia' : 'dias'} obs={diaMesAno(p.data)} />
    </div>
  );
}

function Estimativas({ p, meses }: { p: Prova; meses: Metas['meses'] }) {
  if (meses.every((m) => m.estimativa_s === null)) return <p>Nenhum treino dos últimos 12 meses tem 10 km contínuos. Sem isso, o painel não estima o tempo.</p>;
  const valores = meses.map((m) => (m.estimativa_s === null ? null : -m.estimativa_s));
  // Mais ou menos quatro marcas no eixo, em minutos inteiros.
  const existentes = [...valores.filter((v) => v !== null), -p.tempo_desejado_s];
  const passo = Math.max(1, Math.ceil((Math.max(...existentes) - Math.min(...existentes)) / 4 / 60)) * 60;
  return (
    <>
      <Legenda traco itens={[['var(--corrida)', 'Estimativa'], ['var(--referencia)', `Meta: ${tempo(p.tempo_desejado_s)}`, 'tracejado']]} />
      <Linhas
        coluna="Mês"
        descricao="Tempo estimado para a prova em cada mês, com a linha da meta"
        eixo={escala(existentes, passo)}
        formatar={(v) => tempo(-v)}
        altura={220}
        rotulos={[mesCurto(meses[0].mes), mesCurto(meses.at(-1)!.mes)]}
        series={[{ valores: meses.map(() => -p.tempo_desejado_s), cor: 'var(--referencia)', tracejada: true }, { valores, cor: 'var(--corrida)' }]}
        dicas={meses.map((m) => `${mesCurto(m.mes)}\n${m.estimativa_s === null ? SEM_DADO : tempo(m.estimativa_s)}`)}
      />
    </>
  );
}

function Longoes({ p, longoes }: { p: Prova; longoes: Metas['longoes'] }) {
  if (!longoes.length) return <p>Nenhum longão nas últimas 8 semanas.</p>;
  const maior = Math.max(p.distancia_m, ...longoes.map((l) => l.distancia_m));
  return (
    <div style={{ ['--val' as string]: '118px' }}>
      <BarrasH
        folgada
        itens={[
          ...longoes.map((l) => ({
            rotulo: diaMes(l.data), valor: `${km(l.distancia_m / 1000)}, ${inteiro((l.distancia_m / p.distancia_m) * 100)}%`,
            largura: (l.distancia_m / maior) * 100, cor: 'var(--corrida)', chave: l.id,
          })),
          { rotulo: 'Prova', valor: km(p.distancia_m / 1000), largura: (p.distancia_m / maior) * 100, cor: 'var(--borda)' },
        ]}
      />
    </div>
  );
}

function MetaAnual({ m, anos, esportes }: { m: Meta; anos: number[]; esportes: Modalidade[] }) {
  const nome = `${NOME_DA_META[m.medida]} em ${m.ano}`;
  return (
    <section className="painel meta" aria-label={nome}>
      <h3>{nome}</h3>
      {m.sono_minimo_s !== null && <p className="nota">Com pelo menos {duracao(m.sono_minimo_s / 60)} de sono</p>}
      <p className="percentual">{inteiro(m.percentual)}%</p>
      <div className="progresso" aria-hidden="true">
        <i style={{ width: `${Math.min(m.percentual, 100)}%`, background: m.medida === 'distancia_pedal' ? 'var(--pedal)' : 'var(--corrida)' }} />
      </div>
      <p>{m.medida === 'noites_de_sono' ? inteiro(m.realizado) : km(m.realizado / 1000)} de {quantia(m, m.alvo)}</p>
      <p className="nota">{ESTADO[m.estado]}{m.falta > 0 && m.estado !== 'encerrada' ? `. Falta: ${quantia(m, m.falta)}` : ''}</p>
      <Dobra nome="Editar ou excluir">
        <FormularioDaMeta salvar={salvarMeta.bind(null, m.id)} iniciais={valoresDaMeta(m)} anos={[...new Set([m.ano, ...anos])].sort()} esportes={esportes} botao="Salvar mudanças" />
        <Excluir nome={nome} excluir={excluirCadastro.bind(null, 'anuais', m.id)} />
      </Dobra>
    </section>
  );
}

export default comDados(async function Metas() {
  const [r, esportes] = await Promise.all([api.metas(), esportesDoPlano()]);
  // As provas e a estimativa são de corrida.
  const temCorrida = esportes.includes('corrida');
  const [proxima, ...outras] = r.provas.filter((p) => p.dias_restantes >= 0);
  const passadas = r.provas.filter((p) => p.dias_restantes < 0);
  const anos = [r.ano, r.ano + 1];
  const novaProva = <FormularioDaProva salvar={salvarProva.bind(null, null)} iniciais={{}} botao="Cadastrar prova" />;
  const novaMeta = <FormularioDaMeta salvar={salvarMeta.bind(null, null)} iniciais={{ medida: `distancia_${esportes[0]}`, ano: String(r.ano) }} anos={anos} esportes={esportes} botao="Cadastrar meta" />;

  return (
    <Moldura
      titulo={titulo(r, temCorrida, proxima)}
      sub={proxima ? `${diaMesAno(proxima.data)}, ${km(proxima.distancia_m / 1000)}.` : temCorrida ? 'Acompanhe a preparação para uma prova e os objetivos do ano.' : 'Acompanhe os objetivos do ano.'}
      faixa={proxima && <Bloco>{() => <NumerosDaProva p={proxima} base={r.base} />}</Bloco>}
    >
      {proxima ? (
        <>
          <div className="grade" style={{ ['--min' as string]: '420px' }}>
            <Secao titulo="Estimativa por mês" nota="Cálculo do painel, não do Garmin: o melhor 10 km do mês, com a fórmula de Riegel. Mais alto é mais rápido">
              {() => Estimativas({ p: proxima, meses: r.meses })}
            </Secao>
            <Secao titulo="Longões das últimas 8 semanas" nota="Quanto cada um representa da distância da prova">
              {() => Longoes({ p: proxima, longoes: r.longoes })}
            </Secao>
          </div>
          {/* Com a chave, a confirmação de excluir não passa para a prova seguinte. */}
          <EditarProva key={proxima.id} p={proxima} />
          <Dobra nome="Cadastrar outra prova">{novaProva}</Dobra>
        </>
      ) : temCorrida && (
        <Secao titulo="Sua próxima prova" nota="O painel estima o seu tempo e mostra a preparação">{novaProva}</Secao>
      )}
      {outras.length > 0 && (
        <Secao titulo="Depois dela">
          {outras.map((p) => (
            <div key={p.id}>
              <p><strong>{p.nome}</strong>: {diaMesAno(p.data)}, {km(p.distancia_m / 1000)} em {tempo(p.tempo_desejado_s)}</p>
              <EditarProva p={p} />
            </div>
          ))}
        </Secao>
      )}
      <Secao titulo="Metas do ano">
        {r.metas.length > 0 && <div className="grade">{r.metas.map((m) => <MetaAnual key={m.id} m={m} anos={anos} esportes={esportes} />)}</div>}
        {r.metas.length ? <Dobra nome="Cadastrar outra meta">{novaMeta}</Dobra> : <><p>Nenhuma meta ainda. Escolha a primeira:</p>{novaMeta}</>}
      </Secao>
      {passadas.length > 0 && (
        <Secao titulo="Provas que já passaram">
          {passadas.map((p) => (
            <div key={p.id}>
              <p><strong>{p.nome}</strong>: {diaMesAno(p.data)}, {km(p.distancia_m / 1000)}. A meta era {tempo(p.tempo_desejado_s)}. Veja o treino do dia no <Ir href={`/calendario?mes=${p.data.slice(0, 7)}&dia=${p.data}`}>Calendário</Ir>.</p>
              <EditarProva p={p} />
            </div>
          ))}
        </Secao>
      )}
    </Moldura>
  );
});
