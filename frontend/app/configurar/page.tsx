import type { Metadata } from 'next';
import { redirect } from 'next/navigation';
import { criarConta } from '../../lib/acoes.ts';
import { api } from '../../lib/api.ts';
import { FormularioDeAcesso } from '../../ui/FormularioDeAcesso.tsx';

export const metadata: Metadata = { title: 'Criar conta' };

export default async function Configurar() {
  if ((await api.conta()).configurada) redirect('/entrar');
  return (
    <main className="pagina-acesso">
      <div className="painel">
        <h1>Crie a sua conta</h1>
        <p>Este painel atende uma única pessoa. Depois desta etapa, não é possível criar outra conta.</p>
        <FormularioDeAcesso acao={criarConta} botao="Criar conta" novaConta />
      </div>
    </main>
  );
}
