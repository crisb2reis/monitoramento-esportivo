import type { Metadata } from 'next';
import Link from 'next/link';
import { redirect } from 'next/navigation';
import { api } from '../../lib/api.ts';
import { parametro, type Busca } from '../../lib/endereco.ts';
import { textoDoAviso } from '../../lib/google.ts';
import { EntrarComGoogle } from '../../ui/EntrarComGoogle.tsx';

export const metadata: Metadata = { title: 'Ligar a conta Google' };

/** Depois da senha, a última etapa de quem tinha conta antes da entrada com o Google. */
export default async function Ligar({ searchParams }: { searchParams: Busca }) {
  // Sem sessão, esta consulta leva à entrada.
  const eu = await api.eu();
  if (!eu.com_senha) redirect('/');
  const conta = await api.conta();
  return (
    <main className="pagina-acesso">
      <div className="painel">
        <h1>Ligue a sua conta Google</h1>
        <p>A senha está certa. Escolha agora a conta Google que vai abrir este painel. Seus dados continuam aqui.</p>
        <p>Depois disso, o usuário e a senha antigos são apagados, e a entrada passa a ser só pelo Google.</p>
        <EntrarComGoogle configurado={conta.google} aviso={textoDoAviso(await parametro(searchParams, 'aviso'))} texto="Continuar com o Google" />
        {/* Se o cliente do Google estiver errado, a senha ainda abre o painel. */}
        <p><Link href="/">Agora não</Link></p>
      </div>
    </main>
  );
}
