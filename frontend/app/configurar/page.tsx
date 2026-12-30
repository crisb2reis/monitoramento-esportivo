import type { Metadata } from 'next';
import { redirect } from 'next/navigation';
import { api } from '../../lib/api.ts';
import { parametro, type Busca } from '../../lib/endereco.ts';
import { textoDoAviso } from '../../lib/google.ts';
import { EntrarComGoogle } from '../../ui/EntrarComGoogle.tsx';

export const metadata: Metadata = { title: 'Criar conta' };

export default async function Configurar({ searchParams }: { searchParams: Busca }) {
  const conta = await api.conta();
  if (conta.configurada) redirect('/entrar');
  return (
    <main className="pagina-acesso">
      <div className="painel">
        <h1>Crie a sua conta</h1>
        <p>A primeira conta Google que entrar administra este painel e vê a lista de clientes. As próximas criam contas de cliente, com 7 dias grátis.</p>
        <p>O painel guarda o seu e-mail para identificar a conta, mas não vê a sua senha do Google.</p>
        <EntrarComGoogle configurado={conta.google} aviso={textoDoAviso(await parametro(searchParams, 'aviso'))} />
      </div>
    </main>
  );
}
