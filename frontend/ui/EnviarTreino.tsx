'use client';

import { useActionState, useId, useState } from 'react';
import type { Retorno } from '../lib/acoes.ts';
import type { Modalidade } from '../lib/tipos.ts';
import { recusarArquivo } from '../lib/entrada.ts';
import { useFocoAoSair, useFocoNaVolta } from './foco.ts';

type Acao = (retorno: Retorno, dados: FormData) => Promise<Retorno>;

/** O arquivo grande demais é recusado aqui, antes de sair do navegador. */
export function EnviarTreino({ acao, ficticios, esportes }: { acao: Acao; ficticios: boolean; esportes: Modalidade[] }) {
  const ajuda = useId();
  const [retorno, enviar, enviando] = useActionState(acao, { erro: '', certo: '' });
  const [recusa, setRecusa] = useState('');
  const aoEnviar = useFocoAoSair();
  const formulario = useFocoNaVolta(retorno);
  const erro = recusa || (enviando ? '' : retorno.erro);
  return (
    <form
      ref={formulario}
      action={enviar}
      className="acesso"
      onSubmit={(e) => {
        const arquivo = new FormData(e.currentTarget).get('arquivo');
        const motivo = recusarArquivo(arquivo instanceof File ? arquivo : null);
        setRecusa(motivo);
        if (motivo) e.preventDefault();
        else aoEnviar();
      }}
    >
      <label>
        Arquivo do treino
        <input name="arquivo" type="file" accept=".fit,.zip" aria-describedby={ajuda} aria-invalid={erro ? true : undefined} />
      </label>
      <p id={ajuda} className="nota">Um treino de {esportes.join(' ou ')} por vez, em .fit ou .zip, com até 10 MB. No Garmin Connect, abra o treino no computador e use “Exportar original”.</p>
      {ficticios && <p>O primeiro treino enviado tira os números de exemplo de todas as telas.</p>}
      <p role="alert" className="erro">{erro}</p>
      <button type="submit" className="botao cheio" disabled={enviando}>{enviando ? 'Enviando' : 'Enviar treino'}</button>
    </form>
  );
}
