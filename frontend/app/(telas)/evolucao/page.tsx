import type { Metadata } from 'next';
import { Bloco, Legenda, NOME, Numero, Secao } from '../../../ui/Basicos.tsx';
import { Linhas } from '../../../ui/Graficos.tsx';
import { Moldura } from '../../../ui/Moldura.tsx';
import { comDados } from '../../../ui/Tela.tsx';
import { api } from '../../../lib/api.ts';
import { esportesDoPlano } from '../../../lib/plano.ts';
import { escala } from '../../../lib/escala.ts';
import { decimal, inteiro, mesCurto, mesLongo, ou, ritmo, ritmoPorKm, segundosPorKm, watts } from '../../../lib/formato.ts';

export const metadata: Metadata = { title: 'Evolução' };

const vo2 = (v: number) => (Number.isInteger(v) ? inteiro(v) : decimal(v));
const quando = (m: string) => `${mesCurto(m)} de ${m.slice(0, 4)}`;

/** Primeiro e último mês com dado, ou null se não houver nenhum. */
function extremos(meses: { mes: string }[], valores: (number | null)[]) {
  const com = meses.flatMap((m, i) => (valores[i] === null ? [] : [{ mes: m.mes, valor: valores[i] }]));
  return com.length ? { inicio: com[0], fim: com.at(-1)! } : null;
}
type Extremos = ReturnType<typeof extremos>;

const umMes = (e: NonNullable<Extremos>) => e.inicio.mes === e.fim.mes;

const variacao = (e: NonNullable<Extremos>) => {
  if (umMes(e)) return `está em ${vo2(e.fim.valor)}`;
  const n = Math.round((e.fim.valor - e.inicio.valor) * 10) / 10;
  return n === 0 ? 'ficou estável' : `${n > 0 ? 'subiu' : 'caiu'} ${vo2(Math.abs(n))} ${Math.abs(n) === 1 ? 'ponto' : 'pontos'}`;
};

function titulo(corrida: Extremos, pedal: Extremos, leve: Extremos, potencia: Extremos): string {
  if (!corrida && !pedal) {
    if (leve && !umMes(leve)) {
      // O ritmo está negativo: subir é ficar mais rápido.
      const d = leve.fim.valor - leve.inicio.valor;
      return d === 0 ? 'Seu ritmo leve ficou estável' : `Seu ritmo leve ficou ${segundosPorKm(Math.abs(d))} mais ${d > 0 ? 'rápido' : 'lento'}`;
    }
    if (potencia && !umMes(potencia)) {
      const d = potencia.fim.valor - potencia.inicio.valor;
      return d === 0 ? 'Sua potência em 20 min ficou estável' : `Sua potência em 20 min ${d > 0 ? 'subiu' : 'caiu'} ${watts(Math.abs(d))}`;
    }
    if (leve || potencia) return 'Só há um mês de dados até agora';
    return 'Ainda não há dados para mostrar a evolução';
  }
  if (corrida && pedal) {
    const [c, p] = [variacao(corrida), variacao(pedal)];
    return c === p ? `Seu VO2 máx. ${c} na corrida e no pedal` : `Seu VO2 máx. ${c} na corrida e ${p} no pedal`;
  }
  return `Seu VO2 máx. ${variacao((corrida ?? pedal)!)} ${corrida ? 'na corrida' : 'no pedal'}`;
}

export default comDados(async function Evolucao() {
  const [{ meses }, esportes] = await Promise.all([api.evolucao(), esportesDoPlano()]);
  const [temCorrida, temPedal] = [esportes.includes('corrida'), esportes.includes('pedal')];
  const vc = meses.map((m) => m.vo2_corrida);
  const vp = meses.map((m) => m.vo2_pedal);
  // O ritmo entra negativo: menos segundos por km fica mais alto no gráfico.
  const ritmos = meses.map((m) => (m.ritmo_leve_s_km === null ? null : -m.ritmo_leve_s_km));
  const potencias = meses.map((m) => m.potencia_20min);
  const corrida = extremos(meses, vc);
  const pedal = extremos(meses, vp);
  const leve = extremos(meses, ritmos);
  const potencia = extremos(meses, potencias);
  const rotulos = [quando(meses[0].mes), quando(meses.at(-1)!.mes)];
  const desde = (e: Extremos) => (e && umMes(e) ? `em ${mesLongo(e.fim.mes)}` : e ? `era ${vo2(e.inicio.valor)} em ${mesLongo(e.inicio.mes)}` : 'no período');
  const todos = [...vc, ...vp].filter((v) => v !== null);

  return (
    <Moldura
      titulo={titulo(corrida, pedal, leve, potencia)}
      sub={`De ${rotulos[0]} a ${rotulos[1]}${corrida || pedal ? ', segundo a estimativa do Garmin' : ''}.`}
      faixa={
        !corrida && !pedal ? (
          <p style={{ marginTop: 26 }}>O Garmin não informou o VO2 máx. neste período. Nem todo relógio ou conta traz esse dado.</p>
        ) : (
          <>
            <div className="numeros" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 220px))' }}>
              {temCorrida && <Numero rotulo="Corrida" valor={ou(corrida && corrida.fim.valor, vo2)} unidade="ml/kg/min" obs={desde(corrida)} />}
              {temPedal && <Numero rotulo="Pedal" valor={ou(pedal && pedal.fim.valor, vo2)} unidade="ml/kg/min" obs={desde(pedal)} />}
            </div>
            <div style={{ margin: '22px 0 18px' }}>
              {esportes.length > 1 && <Legenda traco itens={[['var(--corrida-escuro)', 'Corrida'], ['var(--pedal-escuro)', 'Pedal', 'tracejado']]} />}
            </div>
            <Bloco>
              {() => <Linhas
                coluna="Mês"
                descricao={`VO2 máximo por mês, ${esportes.map((e) => (e === 'corrida' ? 'na corrida' : 'no pedal')).join(' e ')}`}
                eixo={escala(todos.flatMap((v) => [v - 1, v + 1]), 2)}
                altura={270}
                pontas={false}
                alinhado
                rotulos={meses.map((m) => mesCurto(m.mes))}
                series={[{ valores: vp, cor: 'var(--pedal-escuro)', tracejada: true }, { valores: vc, cor: 'var(--corrida-escuro)' }]}
                dicas={meses.map((m) => [quando(m.mes), ...esportes.map((e) => `${NOME[e]}: ${ou(m[`vo2_${e}`], vo2)}`)].join('\n'))}
              />}
            </Bloco>
          </>
        )
      }
    >
      <div className="grade" style={{ ['--min' as string]: '420px' }}>
        {temCorrida && <Secao titulo={leve ? `Corrida: ritmo leve de ${ritmoPorKm(-leve.fim.valor)}` : 'Corrida: ritmo leve'} nota="Média das rodagens leves: corridas de duração comum, com menos de 25% do tempo em Z4 e Z5. Mais alto no gráfico é mais rápido">
          {() => leve ? (
            <Linhas
              coluna="Mês"
              descricao="Ritmo médio leve por mês"
              eixo={escala(ritmos, 15)}
              formatar={(v) => ritmo(-v)}
              altura={190}
              rotulos={rotulos}
              series={[{ valores: ritmos, cor: 'var(--corrida)' }]}
              dicas={meses.map((m) => `${quando(m.mes)}\n${ou(m.ritmo_leve_s_km, ritmoPorKm)}`)}
            />
          ) : (
            <p>Nenhuma rodagem leve no período.</p>
          )}
        </Secao>}
        {temPedal && <Secao titulo={potencia ? `Pedal: ${watts(potencia.fim.valor)} em 20 min` : 'Pedal: potência em 20 min'} nota="Melhor média de 20 minutos no mês. Exige medidor de potência">
          {() => potencia ? (
            <Linhas
              coluna="Mês"
              descricao="Melhor potência média de 20 minutos por mês"
              eixo={escala(potencias, 10)}
              altura={190}
              rotulos={rotulos}
              series={[{ valores: potencias, cor: 'var(--pedal)' }]}
              dicas={meses.map((m) => `${quando(m.mes)}\n${ou(m.potencia_20min, watts)}`)}
            />
          ) : (
            <p>Nenhum pedal de 20 minutos ou mais com potência no período. Ela exige um medidor de potência na bicicleta.</p>
          )}
        </Secao>}
      </div>
    </Moldura>
  );
});
