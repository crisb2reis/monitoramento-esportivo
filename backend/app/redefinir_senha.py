"""Troca a senha de quem a esqueceu e encerra as sessões da conta. Exige acesso ao computador do painel.

docker compose exec backend python -m app.redefinir_senha            com uma única conta
docker compose exec backend python -m app.redefinir_senha USUARIO    com mais de uma
"""

import sys
from getpass import getpass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .banco import motor
from .conta import SENHA_MAXIMA, SENHA_MINIMA, cifra, normalizar
from .modelos import SessaoDeAcesso, TentativaDeEntrada, Usuario


def redefinir(s: Session, senha: str, nome: str | None = None) -> str:
    """Devolve o nome do usuário, para quem também o esqueceu."""
    todas = s.scalars(select(Usuario)).all()
    if not todas:
        raise ValueError("Ainda não há conta. Abra o painel para criar.")
    if nome is None and len(todas) > 1:
        raise ValueError("Há mais de uma conta. Informe o usuário depois do comando.")
    usuario = next((u for u in todas if nome is None or u.nome == normalizar(nome)), None)
    if usuario is None:
        raise ValueError("Não há conta com este usuário.")
    if not SENHA_MINIMA <= len(senha) <= SENHA_MAXIMA:
        raise ValueError(f"A senha precisa ter de {SENHA_MINIMA} a {SENHA_MAXIMA} caracteres.")
    usuario.senha_hash = cifra.hash(senha)
    s.execute(delete(SessaoDeAcesso).where(SessaoDeAcesso.usuario_id == usuario.id))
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
            nome = redefinir(s, senha, *sys.argv[1:2])
    except ValueError as erro:
        print(erro, file=sys.stderr)
        return 1
    print(f"Senha trocada. Entre com o usuário {nome}.")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
