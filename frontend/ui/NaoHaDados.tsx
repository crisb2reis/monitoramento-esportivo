import { Ir } from './Ir.tsx';

export function NaoHaDados() {
  return (
    <>
      <h1>Não há dados aqui</h1>
      <p>O endereço não existe ou ainda não há dados para ele.</p>
      <Ir className="botao cheio" href="/">Ir para Hoje</Ir>
    </>
  );
}
