import type { Metadata } from 'next';
import { Bloco, FiltroModalidade, Legenda, lerFiltro, NOME, Numero, Secao } from '../../../ui/Basicos.tsx';
import { BarrasH, Colunas, Linhas } from '../../../ui/Graficos.tsx';
import { Moldura } from '../../../ui/Moldura.tsx';
import { ZONAS } from '../../../ui/zonas.ts';
import { comDados } from '../../../ui/Tela.tsx';
import { api } from '../../../lib/api.ts';
import { parametro, type Busca } from '../../../lib/endereco.ts';
import { esportesDoPlano } from '../../../lib/plano.ts';
import { escala } from '../../../lib/escala.ts';
import { decimal, diaMes, duracao, horas, inteiro, km, ou } from '../../../lib/formato.ts';

export const metadata: Metadata = { title: 'Treino' };

export default comDados(async function Treino({ searchParams }: { searchParams: Busca }) {
  const esportes = await esportesDoPlano();
  const filtro = lerFiltro(await parametro(searchParams, 'modalidade'), esportes);
  const t = await api.treino();
  const [temCorrida, temPedal] = [esportes.includes('corrida'), esportes.includes('pedal')];
  const ultima = t.semanas.at(-1)!;
  const agora = t.carga.at(-1)!;
  const media = t.media_anterior_min;
  const diferenca = media === null ? null : t.total_ultima_min - media;
  const totalZonas = t.zonas_min.reduce((a, b) => a + b, 0);
  const maiorZona = Math.max(...t.zonas_min, 1);
  const dc = t.diferenca_carga_pct;

  return (
    <Moldura
      titulo={
        `${duracao(t.total_ultima_min)} de treino` +
        (diferenca === null ? ' na última semana' : diferenca === 0 ? ', igual à sua média' : `, ${duracao(Math.abs(diferenca))} ${diferenca > 0 ? 'acima' : 'abaixo'} da sua média`)
      }
      sub={`Semana de ${diaMes(ultima.inicio)} a ${diaMes(ultima.fim)}, ${media === null ? 'ainda sem quatro semanas anteriores para comparar' : 'comparada às quatro anteriores'}.`}
      faixa={
        <>
          <div className="linha" style={{ margin: '26px 0 22px' }}>
            <FiltroModalidade valor={filtro} rota="/treino" esportes={esportes} />
            {esportes.length > 1 && <Legenda itens={[['var(--pedal-escuro)', 'Pedal, em cima'], ['var(--corrida-escuro)', 'Corrida, embaixo']]} />}
          </div>
          <Bloco>
            {() => <Colunas
              coluna="Semana"
              descricao="Horas de treino por semana nas últimas 12 semanas"
              eixo={escala([0, ...t.semanas.map((s) => s.corrida.minutos + s.pedal.minutos)], 180)}
              formatar={horas}
              altura={280}
              largura="min(44px, 72%)"
              rotulos={[`semana de ${diaMes(t.semanas[0].inicio)}`, `semana de ${diaMes(ultima.inicio)}`]}
              colunas={t.semanas.map((s) => ({
                dica: [`${diaMes(s.inicio)} a ${diaMes(s.fim)}`, ...esportes.map((e) => `${NOME[e]}: ${duracao(s[e].minutos)}, ${km(s[e].km)}`)].join('\n'),
                partes: [
                  { valor: filtro === 'pedal' ? 0 : s.corrida.minutos, cor: 'var(--corrida-escuro)' },
                  { valor: filtro === 'corrida' ? 0 : s.pedal.minutos, cor: 'var(--pedal-escuro)' },
                ],
              }))}
            />}
          </Bloco>
          <p className="aviso" style={{ marginTop: 10 }}>A semana em andamento não entra.{esportes.length > 1 && ' O filtro muda só este gráfico.'}</p>
          <div className="numeros">
            {temCorrida && <Numero rotulo="Corrida" valor={decimal(ultima.corrida.km)} unidade="km" obs={duracao(ultima.corrida.minutos)} />}
            {temPedal && <Numero rotulo="Pedal" valor={decimal(ultima.pedal.km)} unidade="km" obs={duracao(ultima.pedal.minutos)} />}
            <Numero rotulo="Atividades" valor={inteiro(ultima.quantidade)} obs="na última semana completa" />
            <Numero rotulo="Média anterior" valor={ou(media, (m) => duracao(m).replace(' min', ''))} unidade={media === null ? undefined : 'min'} obs={media === null ? 'precisa de 4 semanas antes desta' : 'nas 4 semanas antes desta'} />
          </div>
        </>
      }
    >
      <div className="grade" style={{ ['--min' as string]: '420px' }}>
        <Secao
          titulo="Tempo em zonas cardíacas"
          nota={
            t.percentual_leve === null
              ? 'Nenhum treino com frequência cardíaca nas últimas 4 semanas' +
                (t.atividades_sem_fc ? `. Treinos sem esse dado: ${t.atividades_sem_fc}` : '')
              : `Últimas 4 semanas, ${duracao(totalZonas)} no total. ${t.percentual_leve}% ficou em Z1 e Z2` +
                (t.atividades_sem_fc ? `. Treinos sem frequência cardíaca, fora da conta: ${t.atividades_sem_fc}` : '')
          }
        >
          {() => <div style={{ ['--rot' as string]: '122px', ['--val' as string]: '92px', ['--alt' as string]: '22px' }}>
            <BarrasH folgada itens={ZONAS.map((z, i) => ({ rotulo: z.nome, valor: duracao(t.zonas_min[i]), largura: (t.zonas_min[i] / maiorZona) * 100, cor: z.cor }))} />
          </div>}
        </Secao>
        <Secao
          titulo="Carga de treino"
          nota={
            agora.longa === null
              ? 'Média diária. A comparação aparece quando houver 42 dias de histórico'
              : dc === null
              ? 'Média diária. Sem carga registrada nos últimos 42 dias'
              : `Média diária. A de 7 dias está ${dc === 0 ? 'igual à' : `${Math.abs(dc)}% ${dc > 0 ? 'acima' : 'abaixo'} da`} de 42 dias`
          }
        >
          {() => (
            <>
              <Legenda traco itens={[['var(--carga)', `7 dias: ${ou(agora.curta, inteiro)}`], ['var(--referencia)', `42 dias: ${ou(agora.longa, inteiro)}`, 'tracejado']]} />
              <Linhas
                descricao="Carga média diária de 7 e de 42 dias"
                eixo={escala([0, ...t.carga.flatMap((c) => [c.curta, c.longa])], 25)}
                altura={210}
                rotulos={[diaMes(t.carga[0].data), diaMes(agora.data)]}
                series={[
                  { valores: t.carga.map((c) => c.longa), cor: 'var(--referencia)', tracejada: true },
                  { valores: t.carga.map((c) => c.curta), cor: 'var(--carga)' },
                ]}
                dicas={t.carga.map((c) => `${diaMes(c.data)}\n7 dias: ${ou(c.curta, inteiro)}\n42 dias: ${ou(c.longa, inteiro)}`)}
              />
            </>
          )}
        </Secao>
      </div>
    </Moldura>
  );
});
