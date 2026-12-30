import type { Metadata } from 'next';
import { Numero, Secao, Sinal } from '../../../ui/Basicos.tsx';
import { FormularioDoTreino, ImportarPlanilha } from '../../../ui/FormulariosDaPlanilha.tsx';
import { Excluir, type Valores } from '../../../ui/FormulariosDeMetas.tsx';
import { Ir } from '../../../ui/Ir.tsx';
import { Moldura } from '../../../ui/Moldura.tsx';
import { comDados } from '../../../ui/Tela.tsx';
import { excluirTreino, salvarTreino } from '../../../lib/acoes.ts';
import { api } from '../../../lib/api.ts';
import { somarDias } from '../../../lib/datas.ts';
import { esportesDoPlano } from '../../../lib/plano.ts';
import { endereco, parametro, type Busca } from '../../../lib/endereco.ts';
import { diaMes, diaMesAno, duracao, inteiro, km, maiuscula, nomeDoDia, numeroDigitavel, plural } from '../../../lib/formato.ts';
import type { Modalidade, Planilha, TreinoNaPlanilha } from '../../../lib/tipos.ts';

export const metadata: Metadata = { title: 'Planilha' };

const ESTADO: Record<TreinoNaPlanilha['estado'], string> = {
  planejado: 'Planejado',
  feito: 'Feito',
  nao_feito: 'Não feito',
  sem_dados: 'Sem dados do Garmin deste dia ainda',
};

/** Distância e duração, só as que existem. */
const medidas = (m?: number | null, s?: number | null) => [m && km(m / 1000), s && duracao(s / 60)].filter(Boolean).join(' em ');
const somar = (treinos: TreinoNaPlanilha[], campo: 'distancia_m' | 'duracao_s') => treinos.reduce((t, x) => t + (x[campo] ?? 0), 0);

const valores = (t: TreinoNaPlanilha): Valores => ({
  data: t.data, modalidade: t.modalidade, nome: t.nome, observacoes: t.observacoes ?? '',
  distancia: t.distancia_m ? numeroDigitavel(t.distancia_m / 1000) : '',
  duracao: t.duracao_s ? numeroDigitavel(t.duracao_s / 60) : '',
});

function Treino({ t, esportes }: { t: TreinoNaPlanilha; esportes: Modalidade[] }) {
  const planejado = medidas(t.distancia_m, t.duracao_s);
  return (
    <div className="item">
      <Sinal de={t.modalidade} />
      <div>
        <p><strong>{t.nome}</strong>{planejado && `: ${planejado}`}</p>
        {t.observacoes && <p className="nota observacoes">{t.observacoes}</p>}
        <p className="nota">
          {ESTADO[t.estado]}
          {t.realizado && <>: <Ir href={`/atividades?id=${t.realizado.atividade_id}`}>{medidas(t.realizado.distancia_m, t.realizado.duracao_s)}</Ir></>}
        </p>
        <details className="dobra">
          <summary>Editar ou excluir<span className="so-leitor"> {t.nome}, {diaMes(t.data)}</span></summary>
          <FormularioDoTreino salvar={salvarTreino.bind(null, t.id)} iniciais={valores(t)} esportes={esportes} botao="Salvar mudanças" />
          <Excluir nome={t.nome} excluir={excluirTreino.bind(null, t.id)} />
        </details>
      </div>
    </div>
  );
}

function titulo(p: Planilha, treinos: TreinoNaPlanilha[], quando: string): string {
  if (!p.total) return 'Monte a sua planilha de treino';
  if (!treinos.length) return `Nenhum treino planejado ${quando}`;
  const feitos = treinos.filter((t) => t.estado === 'feito').length;
  return `${plural(treinos.length, 'treino')} ${quando}, ${plural(feitos, 'feito')}`;
}

export default comDados(async function PlanilhaDeTreino({ searchParams }: { searchParams: Busca }) {
  const [p, esportes] = await Promise.all([api.planilha(await parametro(searchParams, 'semana')), esportesDoPlano()]);
  const [inicio, fim] = [p.dias[0].data, p.dias[6].data];
  const atual = inicio <= p.hoje && p.hoje <= fim;
  const treinos = p.dias.flatMap((d) => d.treinos);
  const semana = (dia?: string) => endereco('/planilha', { semana: dia });
  const novo = (
    // A chave traz a data da semana escolhida para o formulário.
    <FormularioDoTreino key={inicio} salvar={salvarTreino.bind(null, null)} iniciais={{ data: atual ? p.hoje : inicio, modalidade: esportes[0], semanas: '1' }} esportes={esportes} botao="Adicionar treino" repetir />
  );
  return (
    <Moldura
      titulo={titulo(p, treinos, atual ? 'nesta semana' : `de ${diaMes(inicio)} a ${diaMes(fim)}`)}
      sub={p.primeiro_dia && p.ultimo_dia ? `A sua planilha tem ${plural(p.total, 'treino')}, de ${diaMesAno(p.primeiro_dia)} a ${diaMesAno(p.ultimo_dia)}.` : 'Importe a do seu treinador ou crie a sua. O painel mostra o que você já cumpriu.'}
      faixa={p.total > 0 && (
        <>
          {treinos.length > 0 && (
            <div className="numeros">
              <Numero rotulo="Treinos feitos" valor={inteiro(treinos.filter((t) => t.estado === 'feito').length)} obs={`de ${plural(treinos.length, 'planejado')}`} />
              <Numero rotulo="Distância planejada" valor={km(somar(treinos, 'distancia_m') / 1000)} obs={`em ${plural(treinos.filter((t) => t.distancia_m).length, 'treino')}`} />
              <Numero rotulo="Duração planejada" valor={duracao(somar(treinos, 'duracao_s') / 60)} obs={`em ${plural(treinos.filter((t) => t.duracao_s).length, 'treino')}`} />
            </div>
          )}
          <nav className="filtro" aria-label="Semana" style={{ marginTop: 26 }}>
            <Ir className="botao" scroll={false} href={semana(somarDias(inicio, -7))}>Semana anterior</Ir>
            <Ir className="botao" scroll={false} aria-current={atual ? 'true' : undefined} href={semana()}>Esta semana</Ir>
            <Ir className="botao" scroll={false} href={semana(somarDias(inicio, 7))}>Próxima semana</Ir>
          </nav>
        </>
      )}
    >
      {p.total > 0 && (
        <Secao titulo={`Semana de ${diaMes(inicio)} a ${diaMes(fim)}`} nota="Um treino conta como feito quando há uma atividade da mesma modalidade no mesmo dia">
          {!treinos.length && p.primeiro_dia && (p.primeiro_dia > fim || p.ultimo_dia! < inicio) && (
            <p><Ir href={semana(p.primeiro_dia > fim ? p.primeiro_dia : p.ultimo_dia!)}>{p.primeiro_dia > fim ? 'Ir para a primeira semana da planilha' : 'Ir para a última semana da planilha'}</Ir></p>
          )}
          <ul className="semana">
            {p.dias.map((d) => (
              <li key={d.data} className={d.data === p.hoje ? 'hoje' : undefined}>
                <h3>{maiuscula(nomeDoDia(d.data))}, {diaMes(d.data)}{d.data === p.hoje && ' (hoje)'}</h3>
                <div>{d.treinos.length ? d.treinos.map((t) => <Treino key={t.id} t={t} esportes={esportes} />) : <p className="nota">Sem treino planejado</p>}</div>
              </li>
            ))}
          </ul>
        </Secao>
      )}
      <div className="grade" style={{ ['--min' as string]: '340px' }}>
        <Secao titulo="Importar uma planilha" nota="Do Excel ou do Google Planilhas, com um treino por linha">
          <ol className="passos">
            <li>A planilha precisa da coluna <strong>Data</strong>, como 05/01/2027. As outras são Modalidade, Treino, Distância, Duração e Observações, em qualquer ordem.</li>
            <li>Se a sua for diferente, <a href="/planilha/modelo" download>baixe o modelo</a> e passe os treinos para ele.</li>
            <li>No Google Planilhas, use Arquivo, Fazer download, e escolha .xlsx.</li>
          </ol>
          <ImportarPlanilha />
        </Secao>
        <Secao titulo={p.total ? 'Adicionar um treino' : 'Criar do zero'} nota="Monte a planilha treino a treino">{novo}</Secao>
      </div>
      {p.total > 0 && (
        <Secao titulo="Começar de novo" nota="Exclui todos os treinos planejados. As atividades do Garmin ficam">
          <div className="acesso" style={{ alignItems: 'flex-start' }}>
            <Excluir nome={`Planilha inteira, com ${plural(p.total, 'treino')}`} excluir={excluirTreino.bind(null, null)} />
          </div>
        </Secao>
      )}
    </Moldura>
  );
});
