import type { Metadata } from 'next';
import { COR, Legenda, Minis, NOME, Sinal } from '../../../ui/Basicos.tsx';
import { Fonte } from '../../../ui/Fonte.tsx';
import { Moldura } from '../../../ui/Moldura.tsx';
import { comDados } from '../../../ui/Tela.tsx';
import { api } from '../../../lib/api.ts';
import { diaDaSemana } from '../../../lib/datas.ts';
import { endereco, parametro, type Busca } from '../../../lib/endereco.ts';
import { bpm, diaMes, duracao, inteiro, km, maiuscula, mesLongo, nomeDoDia, nomesDosDias, ou, plural, milissegundos, SEM_DADO } from '../../../lib/formato.ts';
import { esportesDoPlano } from '../../../lib/plano.ts';
import { Ir } from '../../../ui/Ir.tsx';

export const metadata: Metadata = { title: 'Calendário' };

const NIVEIS = [
  { cor: 'var(--nivel-0)', nome: 'sem carga' },
  { cor: 'var(--nivel-1)', nome: 'carga leve' },
  { cor: 'var(--nivel-2)', nome: 'carga média' },
  { cor: 'var(--nivel-3)', nome: 'carga alta' },
];

/** De um a três pontos: o nível de carga sem depender da cor. */
const Pontos = ({ nivel }: { nivel: number }) => <span className="pontos" aria-hidden="true">{'•'.repeat(nivel)}</span>;

export default comDados(async function Calendario({ searchParams }: { searchParams: Busca }) {
  const [c, esportes] = await Promise.all([api.calendario(await parametro(searchParams, 'mes')), esportesDoPlano()]);
  // No plano de um esporte, o dia pode ter tido um treino do outro.
  const sem = esportes.length > 1 ? 'sem treino' : `sem ${esportes[0]}`;
  const pedido = await parametro(searchParams, 'dia');
  const passados = c.dias.filter((d) => !d.futuro);
  const sel = passados.find((d) => d.data === pedido) ?? passados.findLast((d) => d.treinos.length) ?? passados.at(-1) ?? c.dias[0];
  const variosAnos = new Set(c.meses.map((m) => m.slice(0, 4))).size > 1;
  const nomeDoMes = (m: string) => maiuscula(mesLongo(m)) + (variosAnos ? ` de ${m.slice(0, 4)}` : '');

  const [media, alta] = c.limites_de_carga;
  const limites = [`abaixo de ${inteiro(media)}`, `de ${inteiro(media)} a ${inteiro(alta - 1)}`, `${inteiro(alta)} ou mais`];

  return (
    <Moldura
      titulo={`${nomeDoMes(c.mes)}: ${plural(c.total_treinos, 'treino')}, ${duracao(c.total_min)} e ${plural(c.dias_sem_treino, 'dia')} ${sem}`}
      sub="Escolha um dia para ver o treino, o sono e o HRV daquela data."
      faixa={
        <div className="linha" style={{ marginTop: 26 }}>
          <nav className="filtro" aria-label="Mês">
            {c.meses.map((m) => (
              <Ir key={m} className="botao" scroll={false} aria-current={m === c.mes ? 'true' : undefined} href={endereco('/calendario', { mes: m })}>
                {nomeDoMes(m)}
              </Ir>
            ))}
          </nav>
        </div>
      }
    >
      <div className="lado" style={{ ['--lado' as string]: '300px' }}>
        <div className="secao">
          <div className="mes">
            {nomesDosDias.map((d) => (
              <div key={d} className="cab" aria-hidden="true">{d}</div>
            ))}
            {c.dias.map((d, i) => {
              const coluna = i === 0 ? { gridColumnStart: diaDaSemana(d.data) + 1 } : {};
              if (d.futuro) {
                return <div key={d.data} className="dia futuro" style={coluna}>{Number(d.data.slice(8))}</div>;
              }
              const nivel = NIVEIS[d.nivel];
              const situacao = d.treinos.length ? (d.carga === null ? 'carga sem dado' : nivel.nome) : d.antes_dos_dados ? 'sem dados' : sem;
              return (
                <Ir
                  key={d.data}
                  className="dia"
                  scroll={false}
                  prefetch={false}
                  href={endereco('/calendario', { mes: c.mes, dia: d.data })}
                  aria-current={d.data === sel.data ? 'date' : undefined}
                  style={{ ...coluna, background: nivel.cor }}
                >
                  <span className="numero-do-dia">
                    <span>
                      <span className="so-leitor">{nomeDoDia(d.data)}, </span>
                      {Number(d.data.slice(8))}
                      <span className="so-leitor"> {diaMes(d.data).split(' ')[1]}, {situacao}</span>
                    </span>
                    <Pontos nivel={d.nivel} />
                  </span>
                  <span>
                    {d.treinos.map((a) => (
                      <span className="treino" key={a.id}>
                        <Sinal de={a.modalidade} />
                        <span>{a.km === null ? '–' : km(a.km)}</span>
                        <span className="so-leitor">, {a.nome}</span>
                      </span>
                    ))}
                  </span>
                </Ir>
              );
            })}
          </div>
          <Legenda itens={esportes.map((e) => [COR[e], `${NOME[e]}, em km`, e === 'pedal' ? e : undefined])} />
          <div className="legenda">
            {NIVEIS.slice(1).map((n, i) => (
              <span key={n.nome}>
                <i className="cor" style={{ background: n.cor }} />
                <Pontos nivel={i + 1} />
                {maiuscula(n.nome)}: {limites[i]}
              </span>
            ))}
          </div>
        </div>
        <section className="painel" aria-label="Dia escolhido" data-detalhe>
          <h2 style={{ fontSize: 30 }}>
            {maiuscula(nomeDoDia(sel.data))}, {diaMes(sel.data)}
          </h2>
          <Fonte />
          {sel.treinos.length === 0 && <p>{sel.antes_dos_dados ? 'As atividades deste dia não foram importadas.' : `Dia ${sem}.`}</p>}
          {sel.treinos.map((a) => (
            <div className="item" key={a.id}>
              <Sinal de={a.modalidade} />
              <div>
                <Ir style={{ fontWeight: 600, fontSize: 17 }} href={`/atividades?id=${a.id}`}>{a.nome}</Ir>
                <div className="nota">
                  {NOME[a.modalidade]}: {ou(a.km, km)} em {duracao(a.minutos)}
                  {a.fc_media !== null && `, ${bpm(a.fc_media)}`}
                </div>
              </div>
            </div>
          ))}
          <Minis
            itens={[
              ['Sono', ou(sel.sono_min, duracao)],
              ['HRV', ou(sel.hrv, milissegundos)],
              ['Carga', sel.nivel ? `${ou(sel.carga, inteiro)}, ${NIVEIS[sel.nivel].nome.replace('carga ', '')}` : sel.antes_dos_dados ? SEM_DADO : ou(sel.carga, inteiro)],
            ]}
          />
        </section>
      </div>
    </Moldura>
  );
});
