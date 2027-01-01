import type { Metadata } from 'next';
import { Bloco, Secao } from '../../../ui/Basicos.tsx';
import { EscolhaDeTreinos } from '../../../ui/EscolhaDeTreinos.tsx';
import { Linhas } from '../../../ui/Graficos.tsx';
import { Ir } from '../../../ui/Ir.tsx';
import { Rolagem } from '../../../ui/Rolagem.tsx';
import { Moldura } from '../../../ui/Moldura.tsx';
import { comDados } from '../../../ui/Tela.tsx';
import { api } from '../../../lib/api.ts';
import { parametro, type Busca } from '../../../lib/endereco.ts';
import { esportesDoPlano } from '../../../lib/plano.ts';
import { escala } from '../../../lib/escala.ts';
import { bpm, comSinal, diaMes, duracao, inteiro, km, metros, ou, porcento, ritmo, ritmoPorKm, segundosPorKm } from '../../../lib/formato.ts';
import type { Detalhe } from '../../../lib/tipos.ts';

export const metadata: Metadata = { title: 'Comparar' };

const CORES = { a: 'var(--comparar-a)', b: 'var(--comparar-b)' };

function resumo(a: Detalhe, b: Detalhe): string {
  if (a.id === b.id) return 'Escolha dois treinos diferentes';
  if (a.ritmo_s_km === null || b.ritmo_s_km === null) return 'Falta o ritmo de um dos treinos';
  const dr = a.ritmo_s_km - b.ritmo_s_km;
  const r = dr === 0 ? 'Mesmo ritmo' : `${segundosPorKm(Math.abs(dr))} mais ${dr < 0 ? 'rápido' : 'lento'}`;
  if (a.fc_media === null || b.fc_media === null) return r;
  const df = a.fc_media - b.fc_media;
  return `${r}, com ${df === 0 ? 'a mesma FC média' : `FC média ${bpm(Math.abs(df))} ${df < 0 ? 'menor' : 'maior'}`}`;
}

const LINHAS: { nome: string; valor: (t: Detalhe) => number | null; formatar: (v: number) => string }[] = [
  { nome: 'Distância', valor: (t) => (t.km === null ? null : Math.round(t.km * 10) / 10), formatar: km },
  { nome: 'Tempo', valor: (t) => Math.round(t.minutos), formatar: duracao },
  { nome: 'Ritmo médio', valor: (t) => t.ritmo_s_km, formatar: ritmoPorKm },
  { nome: 'FC média', valor: (t) => t.fc_media, formatar: bpm },
  { nome: 'Carga', valor: (t) => (t.carga === null ? null : Math.round(t.carga)), formatar: inteiro },
  { nome: 'Batimentos por km', valor: (t) => t.batimentos_por_km, formatar: inteiro },
  { nome: 'Deriva cardíaca', valor: (t) => (t.deriva_pct === null ? null : Math.round(t.deriva_pct)), formatar: porcento },
  { nome: 'Passos por min', valor: (t) => t.metricas.cadencia_media, formatar: inteiro },
  { nome: 'Subida', valor: (t) => t.metricas.subida_m, formatar: metros },
];

export default comDados(async function Comparar({ searchParams }: { searchParams: Busca }) {
  if (!(await esportesDoPlano()).includes('corrida')) {
    return (
      <Moldura titulo="Comparar" sub="Esta tela compara dois longões de corrida.">
        <p>A corrida não faz parte do seu plano. Os seus pedais estão em <Ir href="/atividades">Atividades</Ir>.</p>
      </Moldura>
    );
  }
  const { a, b, opcoes } = await api.comparar(await parametro(searchParams, 'a'), await parametro(searchParams, 'b'));
  if (!a || !b) {
    return (
      <Moldura titulo="Comparar" sub="São necessários dois longões para comparar, e ainda não há essa quantidade.">
        <p>Esta tela compara longões: corridas de 90 minutos ou mais, ou pelo menos 30% mais longas que o seu costume. Se um treino foi classificado errado, corrija o tipo em <Ir href="/atividades?modalidade=corrida">Atividades</Ir>.</p>
      </Moldura>
    );
  }

  const n = Math.max(a.trechos.length, b.trechos.length);
  // Ritmo negativo: mais rápido fica mais alto. Quilômetros que faltam em um treino ficam vazios.
  const linha = (t: Detalhe) => Array.from({ length: n }, (_, i) => (t.trechos[i] === undefined ? null : -t.trechos[i]));
  const noKm = (t: Detalhe, i: number) => ou(t.trechos[i] ?? null, ritmo);

  return (
    <Moldura
      titulo={resumo(a, b)}
      sub={`${a.nome} de ${diaMes(a.data)} em comparação com ${b.nome} de ${diaMes(b.data)}.`}
      faixa={
        <>
          <EscolhaDeTreinos a={a.id} b={b.id} cores={CORES} opcoes={opcoes.map((o) => ({ id: o.id, nome: `${diaMes(o.data)}: ${o.nome}, ${ou(o.km, km)}` }))} />
          {n > 0 && (
            <Bloco>
              {() => <Linhas
                coluna="Quilômetro"
                descricao="Ritmo por quilômetro dos dois treinos"
                eixo={escala([...linha(a), ...linha(b)], 10)}
                formatar={(v) => ritmo(-v)}
                altura={270}
                pontas={false}
                rotulos={['km 1', 'Ritmo por quilômetro. Mais alto é mais rápido', `km ${n}`]}
                series={[{ valores: linha(b), cor: CORES.b, tracejada: true }, { valores: linha(a), cor: CORES.a }]}
                dicas={Array.from({ length: n }, (_, i) => `km ${i + 1}\nA: ${noKm(a, i)}\nB: ${noKm(b, i)}`)}
              />}
            </Bloco>
          )}
        </>
      }
    >
      <Secao titulo="Resumo" nota="Batimentos por km junta ritmo e frequência cardíaca: quanto menor, menos esforço para a mesma distância. Deriva cardíaca é quanto a velocidade por batimento caiu na segunda metade">
        <Rolagem nome="Resumo">
          <table className="folga" style={{ minWidth: 480 }}>
            <thead>
              <tr>
                {['Medida', 'Treino A', 'Treino B', 'A menos B'].map((c) => (
                  <th key={c} scope="col">{c}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {LINHAS.map(({ nome, valor, formatar }) => {
                const [va, vb] = [valor(a), valor(b)];
                const dif = va === null || vb === null ? null : Math.round((va - vb) * 10) / 10;
                return (
                  <tr key={nome}>
                    <th scope="row">{nome}</th>
                    <td>{ou(va, formatar)}</td>
                    <td>{ou(vb, formatar)}</td>
                    <td>{ou(dif, (d) => comSinal(d, formatar))}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Rolagem>
      </Secao>
    </Moldura>
  );
});
