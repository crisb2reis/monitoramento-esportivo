import { connection } from 'next/server';
import { NaoHaDados } from '../ui/NaoHaDados.tsx';

export default async function NaoEncontrado() {
  // Uma página pronta de antemão não teria o nonce que libera os scripts.
  await connection();
  return (
    <main className="faixa aviso-pagina">
      <NaoHaDados />
    </main>
  );
}
