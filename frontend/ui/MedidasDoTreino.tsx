import { escala, passoRedondo } from '../lib/escala.ts';
import { bpm, centimetros, decimal, graus, inteiro, km, kmh, metros, milissegundos, ou, porcento, ritmo, ritmoPorKm, tempo, watts } from '../lib/formato.ts';
import type { Detalhe, DetalheCompleto, Modalidade } from '../lib/tipos.ts';
import { COR } from './Basicos.tsx';
import { EmTabela, Linhas } from './Graficos.tsx';
import { Rolagem } from './Rolagem.tsx';

const cadencia = (m: Modalidade) => (n: number) => `${inteiro(n)} ${m === 'corrida' ? 'passos/min' : 'rpm'}`;

type Medida = [nome: string, valor: string | null, explicacao?: string];
const se = (v: number | null, formatar: (n: number) => string) => (v === null ? null : formatar(v));

/** As medidas que o relógio gravou, em grupos. O que ele não mediu não aparece. */
function grupos(a: Detalhe): [titulo: string, medidas: Medida[]][] {
  const m = a.metricas;
  const corrida = a.modalidade === 'corrida';
  const ritmoDe = (v: number) => ritmoPorKm(3600 / v);
  return [
    ['Esforço', [
      ['FC máxima', se(m.fc_maxima, bpm)],
      ['Efeito aeróbico', se(m.efeito_aerobico, decimal), 'De 0 a 5: quanto o treino estimula a resistência.'],
      ['Efeito anaeróbico', se(m.efeito_anaerobico, decimal), 'De 0 a 5: quanto o treino estimula os esforços curtos e fortes.'],
      ['Deriva cardíaca', se(a.deriva_pct, porcento), `Quanto ${corrida ? 'a velocidade' : 'a potência'} por batimento caiu da primeira para a segunda metade. Negativa quer dizer que você rendeu mais na segunda. Até 5% costuma indicar boa resistência para a duração. Calor e subidas também mudam este número.`],
      ['Calorias', se(m.calorias_kcal, (v) => `${inteiro(v)} kcal`)],
      ['Respiração média', se(m.respiracao_media, (v) => `${inteiro(v)} por min`)],
    ]],
    ['Potência', [
      // No pedal, a média já está nos números principais.
      ['Potência média', corrida ? se(m.potencia_media, watts) : null],
      ['Potência máxima', se(m.potencia_maxima, watts)],
      ['Potência normalizada', se(m.potencia_normalizada, watts), 'Média que dá mais peso aos trechos fortes. Mostra melhor o esforço de um treino irregular.'],
      ['Limiar de potência', se(m.limiar_potencia, watts), 'O valor configurado no relógio: a maior potência que você sustenta por cerca de uma hora.'],
      ['Intensidade', se(m.intensidade, (v) => porcento(v * 100)), 'Potência normalizada em relação ao limiar.'],
      ['TSS', se(m.tss, inteiro), 'Junta duração e intensidade. Uma hora no limiar vale 100.'],
    ]],
    [corrida ? 'Cadência e técnica' : 'Cadência', [
      ['Cadência média', se(m.cadencia_media, cadencia(a.modalidade))],
      ['Cadência máxima', se(m.cadencia_maxima, cadencia(a.modalidade))],
      ['Passada', se(m.passada_mm, centimetros), 'Distância média entre um passo e o outro.'],
      ['Contato com o solo', se(m.contato_solo_ms, milissegundos), 'Tempo de cada pisada no chão. Costuma diminuir quando você corre mais rápido.'],
      ['Oscilação vertical', se(m.oscilacao_vertical_mm, centimetros), 'Quanto o corpo sobe e desce a cada passo.'],
      ['Razão vertical', se(m.razao_vertical_pct, (v) => `${decimal(v)}%`), 'Oscilação dividida pela passada. Menor costuma ser mais econômico.'],
    ]],
    ['Terreno e clima', [
      ['Subida', se(m.subida_m, metros)],
      ['Descida', se(m.descida_m, metros)],
      ['Altitude máxima', se(m.altitude_maxima_m, metros)],
      [corrida ? 'Ritmo mais rápido' : 'Velocidade máxima', se(m.velocidade_maxima_kmh, corrida ? ritmoDe : kmh)],
      ['Temperatura média', se(m.temperatura_media_c, graus), 'Com o relógio no pulso, costuma ficar acima da temperatura do ar.'],
    ]],
  ];
}

export function Medidas({ a }: { a: Detalhe }) {
  const comDado = grupos(a).map(([titulo, medidas]) => [titulo, medidas.filter(([, valor]) => valor !== null)] as const).filter(([, medidas]) => medidas.length);
  if (!comDado.length) {
    return (
      <div>
        <h3>Medidas do relógio</h3>
        <p>Sem outras medidas. Elas vêm do arquivo gravado pelo relógio.</p>
      </div>
    );
  }
  const explicadas = comDado.flatMap(([, medidas]) => medidas).filter(([, , explicacao]) => explicacao);
  return (
    <>
      {comDado.map(([titulo, medidas]) => (
        <div key={titulo}>
          <h3>{titulo}</h3>
          <dl className="medidas">
            {medidas.map(([nome, valor]) => (
              <div key={nome}>
                <dt>{nome}</dt>
                <dd>{valor}</dd>
              </div>
            ))}
          </dl>
        </div>
      ))}
      {explicadas.length > 0 && (
        <details className="dobra">
          <summary>O que cada medida quer dizer</summary>
          <dl className="explicacoes">
            {explicadas.map(([nome, , explicacao]) => (
              <div key={nome}>
                <dt>{nome}</dt>
                <dd>{explicacao}</dd>
              </div>
            ))}
          </dl>
        </details>
      )}
    </>
  );
}

/** Um gráfico para cada curva, todos com o mesmo eixo de tempo, e uma tabela só com os valores. */
export function Curvas({ a }: { a: DetalheCompleto }) {
  const s = a.serie;
  if (!s) return null;
  const curvas = ([
    ['Frequência cardíaca', 'bpm', s.fc, bpm],
    ['Altitude', 'm', s.altitude_m, metros],
    ['Cadência', a.modalidade === 'corrida' ? 'passos/min' : 'rpm', s.cadencia, cadencia(a.modalidade)],
    ['Potência', 'W', s.potencia, watts],
    ['Velocidade', 'km/h', s.velocidade_kmh, kmh],
  ] as [string, string, (number | null)[], (n: number) => string][]).filter(([, , valores]) => valores.length);
  if (!curvas.length) return null;
  const instantes = curvas[0][2].map((_, i) => tempo(i * s.passo_s));
  return (
    <div>
      <h3>Ao longo do treino</h3>
      <div className="curvas">
        {curvas.map(([nome, unidade, valores, formatar]) => (
          <div key={nome}>
            <p className="nota">{nome}, em {unidade}</p>
            <Linhas
              semTabela
              descricao={`${nome} ao longo do treino`}
              eixo={escala(valores, passoRedondo(valores))}
              altura={110}
              pontas={false}
              rotulos={['Início', tempo(Math.round(a.minutos * 60))]}
              series={[{ valores, cor: COR[a.modalidade] }]}
              dicas={valores.map((v, i) => `${instantes[i]}\n${ou(v, formatar)}`)}
            />
          </div>
        ))}
      </div>
      <EmTabela
        descricao="Valores ao longo do treino"
        coluna="Tempo"
        dicas={instantes.map((t, i) => [t, ...curvas.map(([nome, , valores, formatar]) => `${nome}: ${ou(valores[i], formatar)}`)].join('\n'))}
      />
    </div>
  );
}

/** Com uma volta só, a tabela repetiria os números do treino. */
export function Voltas({ a }: { a: DetalheCompleto }) {
  if (a.voltas.length < 2) return null;
  type Volta = DetalheCompleto['voltas'][number];
  const corrida = a.modalidade === 'corrida';
  const colunas = ([
    ['Distância', (v) => km(v.km)],
    ['Tempo', (v) => tempo(v.segundos)],
    corrida ? ['Ritmo', (v) => se(v.ritmo_s_km, ritmo)] : ['km/h', (v) => se(v.velocidade_kmh, decimal)],
    ['FC média', (v) => se(v.fc_media, inteiro)],
    ['FC máx.', (v) => se(v.fc_maxima, inteiro)],
    ['Cadência', (v) => se(v.cadencia_media, inteiro)],
    ['Watts', (v) => se(v.potencia_media, inteiro)],
    ['Subida', (v) => se(v.subida_m, metros)],
  ] as [string, (v: Volta) => string | null][]).filter(([, valor]) => a.voltas.some((v) => valor(v) !== null));
  return (
    <details className="dobra em-tabela">
      <summary>Voltas ({a.voltas.length})</summary>
      <Rolagem nome="Voltas">
        <table>
          <thead>
            <tr>
              <th scope="col">Volta</th>
              {colunas.map(([nome]) => <th key={nome} scope="col">{nome}</th>)}
            </tr>
          </thead>
          <tbody>
            {a.voltas.map((v) => (
              <tr key={v.numero}>
                <th scope="row">{v.numero}</th>
                {colunas.map(([nome, valor]) => <td key={nome}>{valor(v) ?? 'sem dado'}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </Rolagem>
    </details>
  );
}
