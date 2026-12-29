import Link from 'next/link';
import { connection } from 'next/server';

export default async function NaoEncontrado() {
  // Uma página pronta de antemão não teria o nonce que libera os scripts.
  await connection();
  return (
    <main className="faixa aviso-pagina">
      <h2>Não há dados aqui</h2>
      <p>O endereço não existe ou ainda não há dados para ele.</p>
      <Link className="botao cheio" href="/">Ir para Hoje</Link>
      <Link href="/garmin">Ver a conexão com o Garmin</Link>
    </main>
  );
}
