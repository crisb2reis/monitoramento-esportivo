'use client';

import { useActionState, useState } from 'react';
import type { Retorno } from '../lib/acoes.ts';
import { NOME_DA_SITUACAO, NOME_DO_PLANO } from '../lib/clientes.ts';
import { useFocoAoSair, useFocoNaVolta } from './foco.ts';
import { Campo, Escolha, Formulario, type Salvar, type Valores } from './FormulariosDeMetas.tsx';

export function FormularioDoPlano({ salvar, iniciais }: { salvar: Salvar; iniciais: Valores }) {
  const [plano, setPlano] = useState(iniciais.plano);
  return (
    <Formulario salvar={salvar} iniciais={iniciais} botao="Salvar plano">
      {(v, erros) => (
        <>
          <Escolha rotulo="Plano" name="plano" inicial={v.plano} erro={erros.plano} aoMudar={setPlano} opcoes={[['', 'Sem plano'], ...Object.entries(NOME_DO_PLANO)]} />
          {plano === 'um_esporte' && <Escolha rotulo="Esporte" name="modalidade" inicial={v.modalidade} erro={erros.modalidade} opcoes={[['corrida', 'Corrida'], ['pedal', 'Pedal']]} />}
          {plano !== '' && (
            <>
              <Escolha rotulo="Situação" name="situacao" inicial={v.situacao} erro={erros.situacao} opcoes={Object.entries(NOME_DA_SITUACAO)} />
              <Campo rotulo="Válido até" name="valida_ate" type="date" defaultValue={v.valida_ate} erro={erros.valida_ate} ajuda="Último dia de uso. Vazio: sem prazo" />
            </>
          )}
        </>
      )}
    </Formulario>
  );
}

export function FormularioDeAcessoDoCliente({ acao, suspenso }: { acao: (r: Retorno, dados: FormData) => Promise<Retorno>; suspenso: boolean }) {
  const [retorno, enviar, enviando] = useActionState(acao, { erro: '', certo: '' });
  const formulario = useFocoNaVolta(retorno);
  const aoEnviar = useFocoAoSair();
  return (
    <form ref={formulario} action={enviar} onSubmit={aoEnviar} className="acesso">
      {suspenso ? (
        <p>Ao reativar, o cliente volta a entrar com a mesma conta Google. O plano e os dados continuam como estavam.</p>
      ) : (
        <>
          <p>Suspender tira o cliente do painel agora e impede novas entradas. Os dados continuam guardados, e a sincronização para.</p>
          <label>
            Motivo (opcional)
            <input name="motivo" maxLength={200} autoComplete="off" />
          </label>
          <p className="nota">Só o administrador vê o motivo.</p>
        </>
      )}
      <p role="alert" className="erro">{retorno.erro}</p>
      <button type="submit" className={suspenso ? 'botao cheio' : 'botao perigo'} disabled={enviando}>
        {enviando ? 'Aguarde' : suspenso ? 'Reativar acesso' : 'Suspender acesso'}
      </button>
    </form>
  );
}
