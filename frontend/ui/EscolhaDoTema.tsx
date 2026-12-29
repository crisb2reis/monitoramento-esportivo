'use client';

import { useLayoutEffect, useOptimistic, useState, useTransition } from 'react';
import { lerOpcao, TEMAS, type Tema } from '../lib/tema.ts';

const NOME: Record<Tema, string> = { automatico: 'Tema auto', claro: 'Tema claro', escuro: 'Tema escuro' };

/** Muda na hora e guarda a escolha. Se não der para guardar, volta sozinho ao último tema salvo. */
export function EscolhaDoTema({ salvo, acao }: { salvo: Tema; acao: (tema: string) => Promise<void> }) {
  const [tema, mostrar] = useOptimistic(salvo);
  const [erro, setErro] = useState('');
  const [, iniciar] = useTransition();
  // O layout não é refeito ao trocar de tela, e o tema pode ter mudado em outra aba.
  useLayoutEffect(() => {
    if (tema === 'automatico') delete document.documentElement.dataset.tema;
    else document.documentElement.dataset.tema = tema;
  }, [tema]);
  const mudar = (novo: Tema) =>
    iniciar(async () => {
      mostrar(novo);
      try {
        await acao(novo);
        setErro('');
      } catch {
        setErro('Não deu para guardar o tema. Tente de novo.');
      }
    });
  return (
    <>
      <select className="tema" aria-label="Tema" value={tema} onChange={(e) => mudar(lerOpcao(e.target.value))}>
        {TEMAS.map((t) => <option key={t} value={t}>{NOME[t]}</option>)}
      </select>
      <span role="status" className={erro ? undefined : 'so-leitor'}>{erro}</span>
    </>
  );
}
