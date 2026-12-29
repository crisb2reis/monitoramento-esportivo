import Link from 'next/link';

export default function NaoEncontrado() {
  return (
    <main className="faixa aviso-pagina">
      <h2>Não há dados aqui</h2>
      <p>O endereço não existe ou ainda não há dados para ele.</p>
      <Link className="botao cheio" href="/">Ir para Hoje</Link>
    </main>
  );
}
