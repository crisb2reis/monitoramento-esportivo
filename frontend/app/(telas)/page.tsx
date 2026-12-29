import { Bloco, Minis, NOME, Numero, numerosDoTreino, Secao } from '../../ui/Basicos.tsx';
import { Colunas, Linhas } from '../../ui/Graficos.tsx';
import { Fonte } from '../../ui/Fonte.tsx';
import { Moldura } from '../../ui/Moldura.tsx';
import { comDados } from '../../ui/Tela.tsx';
import { api } from '../../lib/api.ts';
import { diasEntre, somarDias } from '../../lib/datas.ts';
import { escala } from '../../lib/escala.ts';
import { bpm, diaMes, diaMesLongo, duracao, horas, inteiro, maiuscula, milissegundos, nomeDoDia, ou, plural, SEM_DADO, semanaDiaMes } from '../../lib/formato.ts';
import type { Noite, NomeFase } from '../../lib/tipos.ts';
import { Ir } from '../../ui/Ir.tsx';

const FASES: { fase: NomeFase; nome: string; cor: string }[] = [
  { fase: 'acordado', nome: 'Acordado', cor: '#ffc9a8' },
  { fase: 'rem', nome: 'REM', cor: '#9dc8f7' },
  { fase: 'leve', nome: 'Leve', cor: '#519ced' },
  { fase: 'profundo', nome: 'Profundo', cor: '#ffffff' },
];
const POSICAO = { abaixo: 'abaixo da sua faixa', dentro: 'na sua faixa', acima: 'acima da sua faixa' };

function Hipnograma({ noite }: { noite: Noite }) {
  const somar = (fases: Noite['fases']) => fases.reduce((s, f) => s + f.minutos, 0);
  const blocos = noite.fases.map((f, i) => ({ ...f, inicio: somar(noite.fases.slice(0, i)) }));
  const total = somar(noite.fases);
  const periodo = noite.inicio && noite.fim && <p className="aviso">Das {noite.inicio} às {noite.fim}</p>;
  if (!total) return periodo ? <div className="fases">{periodo}</div> : null;
  // Sem a ordem das fases, cada barra mostra só a parte da noite e começa na margem.
  const ordem = noite.fases_em_ordem;
  return (
    <div className="fases">
      {FASES.map(({ fase, nome, cor }) => {
        const da = blocos.filter((b) => b.fase === fase);
        return (
          <div className="fase" key={fase}>
            <div>
              {nome}
              {/* Na ordem da noite, uma fase que não aparece durou zero. Só com os totais, ela não foi informada. */}
              <small>{ordem || da.length ? duracao(somar(da)) : SEM_DADO}</small>
            </div>
            <div className="trilho" aria-hidden="true">
              {da.map((b) => (
                <i key={b.inicio} style={{ left: ordem ? `${(b.inicio / total) * 100}%` : 0, width: `${(b.minutos / total) * 100}%`, background: cor }} />
              ))}
            </div>
          </div>
        );
      })}
      {ordem && (
        <div className="fase">
          <span />
          <div className="horas">
            <span>{noite.inicio}</span>
            <span>{noite.fim}</span>
          </div>
        </div>
      )}
      {!ordem && periodo}
    </div>
  );
}

function titulo(noite: Noite, chegou: boolean, posicao: keyof typeof POSICAO | null): string {
  if (!chegou || noite.sono_min === null) return 'Ainda não há dados de sono desta noite';
  const sono = `Você dormiu ${duracao(noite.sono_min)}`;
  if (posicao) return `${sono} e o HRV está ${POSICAO[posicao]}`;
  return noite.hrv === null ? sono : `${sono} e o HRV foi de ${milissegundos(noite.hrv)}, ainda sem faixa pessoal`;
}

/** Diz de quantos dias a média foi feita, porque pode faltar dado em alguns. */
function media(valores: (number | null)[], valor: number | null, formatar: (v: number) => string, um: string): string {
  const n = valores.filter((v) => v !== null).length;
  return valor === null ? 'média ainda sem dado' : `média de ${plural(n, um)}: ${formatar(valor)}`;
}

const nomeDaNoite = (d: string) => `noite de ${nomeDoDia(somarDias(d, -1))} para ${nomeDoDia(d)}, ${diaMesLongo(d)}`;

function subtitulo(data: string, chegou: boolean, ultima: string | null): string {
  if (chegou) return `${maiuscula(nomeDaNoite(data))}.`;
  if (ultima === null) return 'Nenhuma noite foi registrada ainda.';
  return ultima === data
    ? `Os números abaixo são da última noite registrada, a ${nomeDaNoite(ultima)}.`
    : `A última noite registrada é a ${nomeDaNoite(ultima)}. O que já chegou de ${diaMes(data)} está abaixo.`;
}

export default comDados(async function Hoje() {
  const { data, noite, dias, faixa_hrv: faixa, ultimo_treino: treino, ...r } = await api.hoje();
  const rotulos = [diaMes(dias[0].data), diaMes(data)];
  const dicas = (f: (d: (typeof dias)[number]) => string) => dias.map((d) => `${semanaDiaMes(d.data)}\n${f(d)}`);

  return (
    <Moldura
      titulo={titulo(noite, r.noite_chegou, r.posicao_hrv)}
      sub={subtitulo(data, r.noite_chegou, r.ultima_noite)}
      faixa={
        <>
          <Bloco>{() => Hipnograma({ noite })}</Bloco>
          <div className="numeros">
            <Numero rotulo="Pontuação do sono" valor={ou(noite.pontuacao, inteiro)} unidade="de 100" obs={media(dias.map((d) => d.pontuacao), r.media_pontuacao_14, inteiro, 'noite')} />
            <Numero rotulo="HRV noturno" valor={ou(noite.hrv, inteiro)} unidade="ms" obs={faixa ? `sua faixa: ${faixa.minimo} a ${milissegundos(faixa.maximo)}` : 'faixa pessoal ainda sem dado'} />
            <Numero rotulo="FC de repouso" valor={ou(noite.fc_repouso, inteiro)} unidade="bpm" obs={media(dias.slice(-7).map((d) => d.fc_repouso), r.media_fc_repouso_7, bpm, 'dia')} />
            <Numero rotulo="Body Battery" valor={ou(noite.body_battery, inteiro)} unidade="de 100" obs="ao acordar" />
          </div>
        </>
      }
    >
      <div className="grade">
        <Secao titulo="Sono" nota={maiuscula(media(dias.map((d) => d.sono_min), r.media_sono_14, duracao, 'noite'))}>
          {() => <Colunas
            descricao="Duração do sono nas últimas 14 noites"
            eixo={escala([0, 540, ...dias.map((d) => d.sono_min)], 180)}
            formatar={horas}
            altura={180}
            largura="min(20px, 70%)"
            rotulos={rotulos}
            colunas={dias.map((d) => ({
              dica: `${semanaDiaMes(d.data)}\n${ou(d.sono_min, duracao)}`,
              partes: [{ valor: d.sono_min ?? 0, cor: d.data === data ? 'var(--marinho)' : 'var(--noites)' }],
            }))}
          />}
        </Secao>
        <Secao titulo="HRV" nota={faixa ? 'Média noturna em ms. Área destacada: sua faixa' : 'Média noturna em ms'}>
          {() => <Linhas
            descricao="HRV noturno em 14 dias"
            eixo={escala([...(faixa ? [faixa.minimo, faixa.maximo] : []), ...dias.map((d) => d.hrv)], 10)}
            altura={180}
            faixa={faixa ? [faixa.minimo, faixa.maximo] : undefined}
            rotulos={rotulos}
            series={[{ valores: dias.map((d) => d.hrv), cor: 'var(--corrida)' }]}
            dicas={dicas((d) => ou(d.hrv, milissegundos))}
          />}
        </Secao>
        <Secao titulo="Frequência cardíaca de repouso" nota="Batimentos por minuto">
          {() => <Linhas
            descricao="Frequência cardíaca de repouso em 14 dias"
            eixo={escala(dias.flatMap((d) => (d.fc_repouso === null ? [] : [d.fc_repouso - 2, d.fc_repouso + 2])), 4)}
            altura={180}
            rotulos={rotulos}
            series={[{ valores: dias.map((d) => d.fc_repouso), cor: 'var(--corrida)' }]}
            dicas={dicas((d) => ou(d.fc_repouso, bpm))}
          />}
        </Secao>
      </div>
      {treino && (
        <section className="painel">
          <div className="linha">
            <div>
              <h2>
                {{ 0: 'Hoje', 1: 'Ontem' }[diasEntre(treino.data, r.hoje)] ?? 'Último treino'}: {treino.nome}
              </h2>
              <p className="nota">
                {NOME[treino.modalidade]}, {nomeDoDia(treino.data)}, {diaMes(treino.data)}
              </p>
              <Fonte />
            </div>
            <Ir className="botao cheio" href={`/atividades?id=${treino.id}`}>Ver atividade</Ir>
          </div>
          <Minis itens={numerosDoTreino(treino)} />
        </section>
      )}
    </Moldura>
  );
});
