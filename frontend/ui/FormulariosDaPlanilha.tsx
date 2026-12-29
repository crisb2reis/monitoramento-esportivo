'use client';

import { startTransition, useActionState, useEffect, useId, useRef } from 'react';
import { importarPlanilha, lerPlanilha } from '../lib/acoes.ts';
import { diaMesAno, duracao, km, plural } from '../lib/formato.ts';
import type { Importados, LeituraDaPlanilha } from '../lib/tipos.ts';
import { Campo, Escolha, Formulario, type Salvar, type Valores } from './FormulariosDeMetas.tsx';
import { Ir } from './Ir.tsx';
import { Rolagem } from './Rolagem.tsx';

const MODALIDADES = [['corrida', 'Corrida'], ['pedal', 'Pedal']];

function Observacoes({ inicial, erro }: { inicial?: string; erro?: string }) {
  const id = useId();
  return (
    <div className="campo-texto">
      <label htmlFor={id}>Observações (opcional)</label>
      <textarea id={id} name="observacoes" defaultValue={inicial} maxLength={1000} aria-invalid={erro ? true : undefined} aria-describedby={`${id}-ajuda`} />
      <p id={`${id}-ajuda`} className="erro">{erro}</p>
    </div>
  );
}

export function FormularioDoTreino({ salvar, iniciais, botao, repetir }: { salvar: Salvar; iniciais: Valores; botao: string; repetir?: boolean }) {
  return (
    <Formulario salvar={salvar} iniciais={iniciais} botao={botao}>
      {(v, erros) => (
        <>
          <Campo rotulo="Data" name="data" type="date" defaultValue={v.data} erro={erros.data} />
          <Escolha rotulo="Modalidade" name="modalidade" inicial={v.modalidade} erro={erros.modalidade} opcoes={MODALIDADES} />
          <Campo rotulo="Nome do treino (opcional)" name="nome" defaultValue={v.nome} erro={erros.nome} maxLength={80} ajuda="Como Longão ou Intervalado" autoComplete="off" />
          <Campo rotulo="Distância em km (opcional)" name="distancia" inputMode="decimal" defaultValue={v.distancia} erro={erros.distancia} autoComplete="off" />
          <Campo rotulo="Duração em minutos (opcional)" name="duracao" inputMode="decimal" defaultValue={v.duracao} erro={erros.duracao} autoComplete="off" />
          <Observacoes inicial={v.observacoes} erro={erros.observacoes} />
          {repetir && <Campo rotulo="Repetir por quantas semanas" name="semanas" inputMode="numeric" defaultValue={v.semanas} erro={erros.semanas} ajuda="No mesmo dia da semana. Com 1, o treino entra uma vez só" autoComplete="off" />}
        </>
      )}
    </Formulario>
  );
}

// O mesmo limite do backend. Conferir aqui evita enviar o arquivo à toa.
const MAIOR_ARQUIVO = 2 * 1024 * 1024;
const LINHAS_NA_PREVIA = 100;

type Passo =
  | { nome: 'escolher'; erro: string; voltou: boolean }
  | { nome: 'conferir'; leitura: LeituraDaPlanilha; erro: string }
  | { nome: 'pronto'; feito: Importados };

async function avancar(passo: Passo, dados: FormData | null): Promise<Passo> {
  if (dados === null || passo.nome === 'pronto') return { nome: 'escolher', erro: '', voltou: true };
  if (passo.nome === 'escolher') {
    const arquivo = dados.get('arquivo');
    const r = arquivo instanceof File && arquivo.size > MAIOR_ARQUIVO
      ? { erro: 'O arquivo passa de 2 MB. Deixe só a planilha de treino, sem imagens.', valor: null }
      : await lerPlanilha(dados);
    return r.valor ? { nome: 'conferir', leitura: r.valor, erro: '' } : { nome: 'escolher', erro: r.erro, voltou: true };
  }
  const r = await importarPlanilha(passo.leitura.treinos, dados.has('substituir'));
  return r.valor ? { nome: 'pronto', feito: r.valor } : { ...passo, erro: r.erro };
}

/** O passo anterior saiu da tela, então o foco vai para o começo do novo. */
function useFocoAoChegar<T extends HTMLElement>() {
  const alvo = useRef<T>(null);
  useEffect(() => alvo.current?.focus(), []);
  return alvo;
}

export function ImportarPlanilha() {
  const [passo, agir, ocupado] = useActionState(avancar, { nome: 'escolher', erro: '', voltou: false });
  const recomecar = () => startTransition(() => agir(null));
  if (passo.nome === 'conferir') return <Previa leitura={passo.leitura} erro={passo.erro} importar={agir} cancelar={recomecar} ocupado={ocupado} />;
  if (passo.nome === 'pronto') return <Pronto feito={passo.feito} recomecar={recomecar} />;
  return <EscolherArquivo key={passo.voltou ? 'de novo' : 'primeira'} erro={passo.erro} voltou={passo.voltou} ler={agir} ocupado={ocupado} />;
}

function EscolherArquivo({ erro, voltou, ler, ocupado }: { erro: string; voltou: boolean; ler: (dados: FormData) => void; ocupado: boolean }) {
  const id = useId();
  return (
    <form action={ler} className="acesso">
      <div className="campo-texto">
        <label htmlFor={id}>Arquivo .xlsx ou .csv, de até 2 MB</label>
        <input id={id} type="file" name="arquivo" accept=".xlsx,.csv" required autoFocus={voltou} aria-invalid={erro ? true : undefined} aria-describedby={`${id}-erro`} />
        <p id={`${id}-erro`} role="alert" className="erro">{erro}</p>
      </div>
      <button type="submit" className="botao cheio" disabled={ocupado}>{ocupado ? 'Lendo' : 'Conferir antes de importar'}</button>
    </form>
  );
}

function Previa({ leitura, erro, importar, cancelar, ocupado }: {
  leitura: LeituraDaPlanilha;
  erro: string;
  importar: (dados: FormData) => void;
  cancelar: () => void;
  ocupado: boolean;
}) {
  const titulo = useFocoAoChegar<HTMLHeadingElement>();
  const { treinos, recusadas, avisos, descansos } = leitura;
  const notas = [...avisos, ...(descansos ? [`${plural(descansos, 'dia')} de descanso ${descansos === 1 ? 'pulado' : 'pulados'}`] : [])];
  const visiveis = treinos.slice(0, LINHAS_NA_PREVIA);
  return (
    <div className="previa">
      <h3 ref={titulo} tabIndex={-1}>Prévia: {plural(treinos.length, 'treino certo', 'treinos certos')}{recusadas.length > 0 && ` e ${plural(recusadas.length, 'linha com erro', 'linhas com erro')}`}</h3>
      <p>Nada foi gravado ainda.</p>
      {notas.length > 0 && <ul>{notas.map((n) => <li key={n}>{n}.</li>)}</ul>}
      {recusadas.length > 0 && (
        <>
          <p className="erro">Estas linhas não entram. Corrija no arquivo e envie de novo, ou importe só as certas:</p>
          <Rolagem nome="Linhas com erro">
            <ul>{recusadas.map((r) => <li key={r.linha}>Linha {r.linha}: {r.motivo}.</li>)}</ul>
          </Rolagem>
        </>
      )}
      {treinos.length > 0 && (
        <Rolagem nome="Treinos que serão importados">
          <table>
            <thead><tr><th scope="col">Data</th><th scope="col">Treino</th><th scope="col">Modalidade</th><th scope="col">Distância</th><th scope="col">Duração</th></tr></thead>
            <tbody>
              {visiveis.map((t, i) => (
                <tr key={i}>
                  <td>{diaMesAno(t.data)}</td>
                  <th scope="row">{t.nome}</th>
                  <td>{t.modalidade === 'corrida' ? 'Corrida' : 'Pedal'}</td>
                  <td>{t.distancia_m ? km(t.distancia_m / 1000) : '–'}</td>
                  <td>{t.duracao_s ? duracao(t.duracao_s / 60) : '–'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Rolagem>
      )}
      {treinos.length > visiveis.length && <p className="nota">A prévia mostra os primeiros {LINHAS_NA_PREVIA}. Todos os {plural(treinos.length, 'treino')} serão importados.</p>}
      <form action={importar} className="acesso">
        {treinos.length > 0 && (
          <>
            <label className="opcao">
              <input type="checkbox" name="substituir" />
              <span>Substituir o que já estiver planejado entre o primeiro e o último dia do arquivo</span>
            </label>
            <button type="submit" className="botao cheio" disabled={ocupado}>{ocupado ? 'Importando' : `Importar ${plural(treinos.length, 'treino')}`}</button>
          </>
        )}
        <p role="alert" className="erro">{erro}</p>
        <button type="button" className="botao" onClick={cancelar} disabled={ocupado}>Escolher outro arquivo</button>
      </form>
    </div>
  );
}

function Pronto({ feito, recomecar }: { feito: Importados; recomecar: () => void }) {
  const texto = useFocoAoChegar<HTMLParagraphElement>();
  return (
    <div className="previa">
      <p ref={texto} tabIndex={-1} className="certo">
        {feito.importados ? `${plural(feito.importados, 'treino importado', 'treinos importados')}, de ${diaMesAno(feito.primeiro_dia)} a ${diaMesAno(feito.ultimo_dia)}.` : 'Nenhum treino novo.'}
        {feito.repetidos > 0 && ` ${plural(feito.repetidos, 'já estava', 'já estavam')} na planilha.`}
      </p>
      <p><Ir href={`/planilha?semana=${feito.primeiro_dia}`}>Ver a primeira semana do arquivo</Ir></p>
      <p><button type="button" className="botao" onClick={recomecar}>Importar outro arquivo</button></p>
    </div>
  );
}
