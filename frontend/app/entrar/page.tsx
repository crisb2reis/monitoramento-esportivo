import type { Metadata } from 'next';
import { redirect } from 'next/navigation';
import { entrar } from '../../lib/acoes.ts';
import { api } from '../../lib/api.ts';
import { FormularioDeAcesso } from '../../ui/FormularioDeAcesso.tsx';

export const metadata: Metadata = { title: 'Entrar' };

export default async function Entrar() {
  if (!(await api.conta()).configurada) redirect('/configurar');
  return (
    <main className="pagina-acesso">
      <div className="painel">
        <h1>Entrar no painel</h1>
        <FormularioDeAcesso acao={entrar} botao="Entrar" />
      </div>
    </main>
  );
}
