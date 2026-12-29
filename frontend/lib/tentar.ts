import { unstable_rethrow } from 'next/navigation';

/** Para um bloco da tela: se a consulta falhar, devolve null e o restante da tela continua. */
export async function tentar<T>(consulta: Promise<T>): Promise<T | null> {
  try {
    return await consulta;
  } catch (erro) {
    // O pedido de entrar de novo e o "não encontrado" não são falhas.
    unstable_rethrow(erro);
    console.error(erro);
    return null;
  }
}
