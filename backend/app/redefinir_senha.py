"""Troca a senha de quem a esqueceu e encerra todas as sessões. Exige acesso ao computador do painel.

docker compose exec backend python -m app.redefinir_senha
"""

import sys
from getpass import getpass

from sqlalchemy import delete
from sqlalchemy.orm import Session

from .banco import motor
from .conta import SENHA_MAXIMA, SENHA_MINIMA, cifra
from .modelos import SessaoDeAcesso, TentativaDeEntrada, Usuario


def redefinir(s: Session, senha: str) -> str:
    """Devolve o nome do usuário, para quem também o esqueceu."""
    usuario = s.get(Usuario, 1)
    if usuario is None:
        raise ValueError("Ainda não há conta. Abra o painel para criar.")
    if not SENHA_MINIMA <= len(senha) <= SENHA_MAXIMA:
        raise ValueError(f"A senha precisa ter de {SENHA_MINIMA} a {SENHA_MAXIMA} caracteres.")
    usuario.senha_hash = cifra.hash(senha)
    s.execute(delete(SessaoDeAcesso))
    s.execute(delete(TentativaDeEntrada))
    s.commit()
    return usuario.nome


def principal() -> int:
    senha = getpass("Nova senha: ")
    if senha != getpass("Repita a senha: "):
        print("As senhas não são iguais.", file=sys.stderr)
        return 1
    try:
        with Session(motor) as s:
            nome = redefinir(s, senha)
    except ValueError as erro:
        print(erro, file=sys.stderr)
        return 1
    print(f"Senha trocada. Entre com o usuário {nome}.")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
