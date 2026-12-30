"""Recupera uma conta: define uma senha provisória, desliga a conta Google e encerra as sessões.

Serve para quem perdeu o acesso à conta Google, quer trocar de conta ou esqueceu a senha antiga. Na
próxima entrada, a senha libera a ligação com uma conta Google. Exige acesso ao computador do painel.

docker compose exec backend python -m app.redefinir_senha            com uma única conta
docker compose exec backend python -m app.redefinir_senha USUARIO    com mais de uma, como conta-1
"""

import sys
from getpass import getpass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .banco import identificar, motor
from .conta import SENHA_MAXIMA, SENHA_MINIMA, cifra, esquecer_tentativas, normalizar
from .modelos import SessaoDeAcesso, Usuario


def nome_de(usuario: Usuario) -> str:
    """Uma conta ligada ao Google não tem nome de usuário."""
    return usuario.nome or f"conta-{usuario.id}"


def descrever(usuario: Usuario) -> str:
    """Para não mexer na conta de outra pessoa por engano."""
    detalhes = [d for d in (usuario.email, "administrador" if usuario.admin else None) if d]
    return nome_de(usuario) + (f" ({', '.join(detalhes)})" if detalhes else "")


def redefinir(s: Session, senha: str, nome: str | None = None) -> str:
    """Devolve o nome do usuário, que a pessoa pode não saber."""
    todas = s.scalars(select(Usuario)).all()
    if not todas:
        raise ValueError("Ainda não há conta. Abra o painel para criar.")
    if nome is None and len(todas) > 1:
        raise ValueError("Há mais de uma conta. Informe uma: " + ", ".join(map(descrever, todas)))
    usuario = next((u for u in todas if nome is None or nome_de(u) == normalizar(nome)), None)
    if usuario is None:
        raise ValueError("Não há conta com este usuário.")
    if not SENHA_MINIMA <= len(senha) <= SENHA_MAXIMA:
        raise ValueError(f"A senha precisa ter de {SENHA_MINIMA} a {SENHA_MAXIMA} caracteres.")
    # Antes de identificar a conta, a API não pode mudar o nome nem a ligação com o Google.
    identificar(s, usuario.id)
    nome = nome_de(usuario)
    esquecer_tentativas(s, nome)
    usuario.nome, usuario.senha_hash, usuario.google_sub = nome, cifra.hash(senha), None
    s.execute(delete(SessaoDeAcesso).where(SessaoDeAcesso.usuario_id == usuario.id))
    s.commit()
    return nome


def principal() -> int:
    senha = getpass("Senha provisória: ")
    if senha != getpass("Repita a senha: "):
        print("As senhas não são iguais.", file=sys.stderr)
        return 1
    try:
        with Session(motor) as s:
            nome = redefinir(s, senha, *sys.argv[1:2])
            conta = descrever(s.scalars(select(Usuario).where(Usuario.nome == nome)).one())
    except ValueError as erro:
        print(erro, file=sys.stderr)
        return 1
    print(f"Senha provisória definida para {conta}.")
    print(f"Entre com o usuário {nome} e esta senha para ligar uma conta Google.")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
