import type { ReactNode } from 'react';
import { Navegacao } from './Navegacao.tsx';

/** O menu com um aviso no lugar da tela: carregando, erro ou endereço sem dados. */
export function Casca({ children }: { children: ReactNode }) {
  return (
    <>
      <header className="topo curto">
        <div className="faixa barra">
          <Navegacao />
        </div>
      </header>
      <main className="faixa aviso-pagina">{children}</main>
    </>
  );
}
