import type { Metadata } from 'next';
import { Bloco, Legenda, Secao } from '../../../ui/Basicos.tsx';
import { Linhas } from '../../../ui/Graficos.tsx';
import { Ir } from '../../../ui/Ir.tsx';
import { Rolagem } from '../../../ui/Rolagem.tsx';
import { Moldura } from '../../../ui/Moldura.tsx';
import { comDados } from '../../../ui/Tela.tsx';
import { api } from '../../../lib/api.ts';
import { esportesDoPlano } from '../../../lib/plano.ts';
import { escala } from '../../../lib/escala.ts';
import { comSinal, diaMes, esforco, listar, ou, SEM_DADO, tempo, trecho, watts } from '../../../lib/formato.ts';
import type { Recordes } from '../../../lib/tipos.ts';

export const metadata: Metadata = { title: 'Recordes' };

const VINTE_MINUTOS = 1200;

function titulo({ corrida, potencia }: Recordes): string {
  const novos = corrida.filter((r) => r.recente).map((r) => trecho(r.metros / 1000));
  if (novos.length) return `${novos.length === 1 ? 'Recorde novo' : 'Recordes novos'} em ${listar(novos)} nos últimos 30 dias`;
  const p = potencia.find((x) => x.segundos === VINTE_MINUTOS);
  if (p && p.atual !== null && p.anterior !== null && p.atual > p.anterior) {
    return `Sua potência em ${esforco(VINTE_MINUTOS)} subiu ${watts(p.atual - p.anterior)} em 90 dias`;
  }
  if (corrida.every((r) => r.atual === null) && potencia.every((x) => x.atual === null)) return 'Ainda não há recordes para mostrar';
  return 'Nenhum recorde novo nos últimos 30 dias';
}

function Corrida({ ano, corrida }: Recordes) {
  if (corrida.every((r) => r.atual === null)) {
    return <p>Nenhuma corrida de {ano} tem o ritmo registrado pelo relógio em pelo menos {trecho(1)} contínuo. Treinos com falha de GPS ficam de fora.</p>;
  }
  return (
    <Rolagem nome="Melhores tempos na corrida">
      <table className="folga" style={{ minWidth: 480 }}>
        <thead>
          <tr>
            {['Distância', 'Melhor tempo', 'Data', 'Marca anterior'].map((c) => (
              <th key={c} scope="col">{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {corrida.map(({ metros, atual, anterior }) => (
            <tr key={metros}>
              <th scope="row">{trecho(metros / 1000)}</th>
              <td>{atual ? tempo(atual.valor) : SEM_DADO}</td>
              <td>{atual ? <Ir href={`/atividades?id=${atual.atividade_id}`}>{diaMes(atual.data)}</Ir> : SEM_DADO}</td>
              <td>{anterior ? `${tempo(anterior.valor)}, em ${diaMes(anterior.data)}` : atual ? 'primeira do ano' : SEM_DADO}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Rolagem>
  );
}

function Potencia({ potencia }: Recordes) {
  if (potencia.every((p) => p.atual === null && p.anterior === null)) {
    return <p>Nenhum pedal com potência nos últimos 180 dias. A curva exige um medidor de potência na bicicleta.</p>;
  }
  const semAntes = potencia.every((p) => p.anterior === null);
  return (
    <>
      {semAntes && <p>Ainda não há pedais com potência nos 90 dias anteriores para comparar.</p>}
      <Legenda traco itens={[['var(--pedal)', 'Últimos 90 dias'], ['var(--referencia)', '90 dias anteriores', 'tracejado']]} />
      <Bloco>
        {() => (
          <Linhas
            semTabela
            descricao="Maior potência média por duração do esforço"
            eixo={escala([0, ...potencia.flatMap((p) => [p.atual, p.anterior])], 200)}
            altura={240}
            pontas={false}
            alinhado
            rotulos={potencia.map((p) => esforco(p.segundos))}
            series={[
              { valores: potencia.map((p) => p.anterior), cor: 'var(--referencia)', tracejada: true },
              { valores: potencia.map((p) => p.atual), cor: 'var(--pedal)' },
            ]}
            dicas={potencia.map((p) => `${esforco(p.segundos)}\nÚltimos 90 dias: ${ou(p.atual, watts)}\nAnteriores: ${ou(p.anterior, watts)}`)}
          />
        )}
      </Bloco>
      <Rolagem nome="Potência por duração">
        <table className="folga" style={{ minWidth: 480 }}>
          <thead>
            <tr>
              {['Duração', 'Últimos 90 dias', '90 dias anteriores', 'Diferença'].map((c) => (
                <th key={c} scope="col">{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {potencia.map(({ segundos, atual, anterior }) => (
              <tr key={segundos}>
                <th scope="row">{esforco(segundos)}</th>
                <td>{ou(atual, watts)}</td>
                <td>{ou(anterior, watts)}</td>
                <td>{atual === null || anterior === null ? SEM_DADO : comSinal(atual - anterior, watts)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Rolagem>
    </>
  );
}

export default comDados(async function Recordes() {
  const [r, esportes] = await Promise.all([api.recordes(), esportesDoPlano()]);
  return (
    <Moldura titulo={titulo(r)} sub="Calculados pelo painel com os seus treinos. Podem ser diferentes dos recordes do Garmin Connect.">
      {esportes.includes('corrida') && <Secao titulo={`Corrida em ${r.ano}`} nota="Melhor tempo em qualquer trecho contínuo de um treino. Pausas contam no tempo">
        {() => Corrida(r)}
      </Secao>}
      {esportes.includes('pedal') && <Secao titulo="Curva de potência no pedal" nota="Maior média de potência que você segurou em cada duração">
        {() => Potencia(r)}
      </Secao>}
    </Moldura>
  );
});
