import type { Metadata } from 'next';
import { FiltroModalidade, Legenda, lerFiltro, Numero, Secao } from '../../ui/Basicos.tsx';
import { BarrasH, Colunas, Linhas } from '../../ui/Graficos.tsx';
import { Moldura } from '../../ui/Moldura.tsx';
import { ZONAS } from '../../ui/zonas.ts';
import { api } from '../../lib/api.ts';
import { parametro, type Busca } from '../../lib/endereco.ts';
import { escala } from '../../lib/escala.ts';
import { decimal, diaMes, duracao } from '../../lib/formato.ts';

export const metadata: Metadata = { title: 'Treino' };

export default async function Treino({ searchParams }: { searchParams: Busca }) {
  const filtro = lerFiltro(await parametro(searchParams, 'modalidade'));
  const t = await api.treino();
  const ultima = t.semanas.at(-1)!;
  const agora = t.carga.at(-1)!;
  const diferenca = t.total_ultima_min - t.media_anterior_min;
  const totalZonas = t.zonas_min.reduce((a, b) => a + b, 0);
  const maiorZona = Math.max(...t.zonas_min, 1);
  const dc = t.diferenca_carga_pct;

  return (
    <Moldura
      titulo={
        `${duracao(t.total_ultima_min)} de treino, ` +
        (diferenca === 0 ? 'igual à sua média' : `${duracao(Math.abs(diferenca))} ${diferenca > 0 ? 'acima' : 'abaixo'} da sua média`)
      }
      sub={`Semana de ${diaMes(ultima.inicio)} a ${diaMes(ultima.fim)}, comparada às quatro anteriores.`}
      faixa={
        <>
          <div className="linha" style={{ margin: '26px 0 22px' }}>
            <FiltroModalidade valor={filtro} rota="/treino" />
            <Legenda itens={[['var(--pedal-escuro)', 'Pedal'], ['var(--corrida-escuro)', 'Corrida']]} />
          </div>
          <Colunas
            descricao="Horas de treino por semana nas últimas 12 semanas"
            eixo={escala([0, ...t.semanas.map((s) => s.corrida.minutos + s.pedal.minutos)], 180)}
            formatar={(v) => `${v / 60} h`}
            altura={280}
            largura="min(44px, 72%)"
            rotulos={[`semana de ${diaMes(t.semanas[0].inicio)}`, `semana de ${diaMes(ultima.inicio)}`]}
            colunas={t.semanas.map((s) => ({
              dica: `${diaMes(s.inicio)} a ${diaMes(s.fim)}\nCorrida: ${duracao(s.corrida.minutos)}, ${decimal(s.corrida.km)} km\nPedal: ${duracao(s.pedal.minutos)}, ${decimal(s.pedal.km)} km`,
              partes: [
                { valor: filtro === 'pedal' ? 0 : s.corrida.minutos, cor: 'var(--corrida-escuro)' },
                { valor: filtro === 'corrida' ? 0 : s.pedal.minutos, cor: 'var(--pedal-escuro)' },
              ],
            }))}
          />
          <p className="aviso" style={{ marginTop: 10 }}>O filtro muda só o gráfico acima.</p>
          <div className="numeros">
            <Numero rotulo="Corrida" valor={decimal(ultima.corrida.km)} unidade="km" obs={duracao(ultima.corrida.minutos)} />
            <Numero rotulo="Pedal" valor={decimal(ultima.pedal.km)} unidade="km" obs={duracao(ultima.pedal.minutos)} />
            <Numero rotulo="Atividades" valor={ultima.quantidade} obs="na última semana completa" />
            <Numero rotulo="Média anterior" valor={duracao(t.media_anterior_min).replace(' min', '')} unidade="min" obs="nas 4 semanas antes desta" />
          </div>
        </>
      }
    >
      <div className="grade" style={{ ['--min' as string]: '420px' }}>
        <Secao
          titulo="Tempo em zonas cardíacas"
          nota={
            t.percentual_leve === null
              ? 'Nenhum treino com frequência cardíaca nas últimas 4 semanas'
              : `Últimas 4 semanas, ${duracao(totalZonas)} no total. ${t.percentual_leve}% ficou em Z1 e Z2` +
                (t.atividades_sem_fc ? `. Treinos sem frequência cardíaca, fora da conta: ${t.atividades_sem_fc}` : '')
          }
        >
          <div style={{ ['--rot' as string]: '122px', ['--val' as string]: '92px', ['--alt' as string]: '22px' }}>
            <BarrasH folgada itens={ZONAS.map((z, i) => ({ rotulo: z.nome, valor: duracao(t.zonas_min[i]), largura: (t.zonas_min[i] / maiorZona) * 100, cor: z.cor }))} />
          </div>
        </Secao>
        <Secao
          titulo="Carga de treino"
          nota={
            dc === null
              ? 'Média diária. Sem carga registrada nos últimos 42 dias'
              : `Média diária. A de 7 dias está ${dc === 0 ? 'igual à' : `${Math.abs(dc)}% ${dc > 0 ? 'acima' : 'abaixo'} da`} de 42 dias`
          }
        >
          <Legenda traco itens={[['#6a4ce2', `7 dias: ${Math.round(agora.curta)}`], ['#7b8794', `42 dias: ${Math.round(agora.longa)}`]]} />
          <Linhas
            descricao="Carga média diária de 7 e de 42 dias"
            eixo={escala([0, ...t.carga.flatMap((c) => [c.curta, c.longa])], 25)}
            altura={210}
            rotulos={[diaMes(t.carga[0].data), diaMes(agora.data)]}
            series={[
              { valores: t.carga.map((c) => c.longa), cor: '#7b8794' },
              { valores: t.carga.map((c) => c.curta), cor: '#6a4ce2' },
            ]}
            dicas={t.carga.map((c) => `${diaMes(c.data)}\n7 dias: ${Math.round(c.curta)}\n42 dias: ${Math.round(c.longa)}`)}
          />
        </Secao>
      </div>
    </Moldura>
  );
}
