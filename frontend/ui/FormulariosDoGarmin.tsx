'use client';

import { useActionState, useState } from 'react';
import type { Retorno } from '../lib/acoes.ts';
import { useFocoNaVolta } from './foco.ts';

type Acao = (retorno: Retorno, dados: FormData) => Promise<Retorno>;
const INICIO: Retorno = { erro: '', certo: '' };

function Resultado({ erro, certo }: Retorno) {
  return (
    <>
      <p role="alert" className="erro">{erro}</p>
      <p role="status" className="certo">{certo}</p>
    </>
  );
}

export function FormularioDaChave({ acao, conectado }: { acao: Acao; conectado: boolean }) {
  const [retorno, enviar, enviando] = useActionState(acao, INICIO);
  const formulario = useFocoNaVolta(retorno);
  return (
    <form ref={formulario} action={enviar} className="acesso">
      <label>
        Chave do Garmin
        <input name="chave" type="password" required autoComplete="off" spellCheck={false} />
      </label>
      <label>
        Vence em
        <input name="vence_em" type="date" required defaultValue={retorno.venceEm} />
      </label>
      <p className="nota">A chave é testada antes de ser salva e nunca mais aparece aqui.</p>
      {/* Depois de desconectar, a mensagem de sucesso não vale mais. */}
      <Resultado erro={retorno.erro} certo={conectado ? retorno.certo : ''} />
      <button type="submit" className="botao cheio" disabled={enviando}>{enviando ? 'Testando a chave' : 'Testar e salvar'}</button>
    </form>
  );
}

export function DesconectarGarmin({ acao, conectado }: { acao: Acao; conectado: boolean }) {
  const [retorno, enviar, enviando] = useActionState(acao, INICIO);
  const formulario = useFocoNaVolta(retorno);
  const [apagar, setApagar] = useState(!conectado);
  // O React limpa o formulário depois de cada resposta. A escolha volta ao início junto com ele.
  const [visto, setVisto] = useState(retorno);
  if (retorno !== visto) {
    setVisto(retorno);
    setApagar(!conectado);
  }
  return (
    <form ref={formulario} action={enviar} className="acesso">
      {conectado ? (
        <fieldset>
          <legend>O que fazer com os dados já importados?</legend>
          <label className="opcao">
            <input type="radio" name="dados" value="manter" checked={!apagar} onChange={() => setApagar(false)} />
            Manter os dados e remover só a chave
          </label>
          <label className="opcao">
            <input type="radio" name="dados" value="apagar" checked={apagar} onChange={() => setApagar(true)} />
            Apagar os dados e a chave
          </label>
        </fieldset>
      ) : (
        <>
          <p>O Garmin está desconectado, mas os dados importados e os treinos enviados continuam no painel.</p>
          <input type="hidden" name="dados" value="apagar" />
        </>
      )}
      {apagar && (
        <label className="opcao">
          <input type="checkbox" name="confirmo" required />
          Entendo que os dados importados do Garmin e os treinos enviados por arquivo serão apagados e que isso não pode ser desfeito
        </label>
      )}
      <Resultado {...retorno} />
      <button type="submit" className={apagar ? 'botao perigo' : 'botao'} disabled={enviando}>
        {enviando ? 'Aguarde' : !conectado ? 'Apagar os dados' : apagar ? 'Desconectar e apagar' : 'Desconectar'}
      </button>
    </form>
  );
}

export function ApagarTudo({ acao }: { acao: Acao }) {
  const [retorno, enviar, enviando] = useActionState(acao, INICIO);
  const formulario = useFocoNaVolta(retorno);
  return (
    <details className="dobra">
      <summary>Apagar tudo e recomeçar</summary>
      <form ref={formulario} action={enviar} className="acesso">
        <p>Apaga os dados importados, as provas, as metas, a chave do Garmin e a sua conta, com a assinatura, se houver. Não pode ser desfeito.</p>
        <p>As cópias de backup são arquivos na pasta <code>copias</code> e continuam lá até você apagar.</p>
        <label>
          Para confirmar, escreva APAGAR TUDO
          <input name="confirmacao" required autoComplete="off" autoCapitalize="characters" spellCheck={false} />
        </label>
        <Resultado {...retorno} />
        <button type="submit" className="botao perigo" disabled={enviando}>{enviando ? 'Apagando' : 'Apagar tudo'}</button>
      </form>
    </details>
  );
}
