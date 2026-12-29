'use client';

import { useState, useTransition } from 'react';
import { lerOpcao, TEMAS, type Tema } from '../lib/tema.ts';

const NOME: Record<Tema, string> = { automatico: 'Tema auto', claro: 'Tema claro', escuro: 'Tema escuro' };

function aplicar(tema: Tema) {
  if (tema === 'automatico') delete document.documentElement.dataset.tema;
  else document.documentElement.dataset.tema = tema;
}

/** Muda na hora e guarda a escolha. Se não der para guardar, volta ao tema anterior. */
export function EscolhaDoTema({ salvo, acao }: { salvo: Tema; acao: (tema: string) => Promise<void> }) {
  const [tema, setTema] = useState(salvo);
  const [erro, setErro] = useState('');
  const [, iniciar] = useTransition();
  const mudar = (novo: Tema) => {
    const antes = tema;
    setTema(novo);
    setErro('');
    aplicar(novo);
    iniciar(async () => {
      try {
        await acao(novo);
      } catch {
        aplicar(antes);
        setTema(antes);
        setErro('Não deu para guardar o tema. Tente de novo.');
      }
    });
  };
  return (
    <>
      <select className="tema" aria-label="Tema" value={tema} onChange={(e) => mudar(lerOpcao(e.target.value))}>
        {TEMAS.map((t) => <option key={t} value={t}>{NOME[t]}</option>)}
      </select>
      <span role="status" className={erro ? undefined : 'so-leitor'}>{erro}</span>
    </>
  );
}
