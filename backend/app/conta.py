"""Conta, entrada e saída. O banco aceita várias contas, mas o cadastro só abre a primeira."""

import hashlib
import logging
import secrets
from datetime import UTC, datetime, timedelta
from math import ceil
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AfterValidator, BaseModel, SecretStr, StringConstraints
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .banco import Sessao, identificar
from .config import config
from .modelos import SessaoDeAcesso, TentativaDeEntrada, Usuario

registro = logging.getLogger(__name__)

DURACAO = timedelta(days=30)
SENHA_MINIMA = 10
SENHA_MAXIMA = 128
TENTATIVAS = 10
JANELA = timedelta(minutes=15)

cifra = PasswordHasher()  # Argon2id
# Conferido quando o usuário não existe, para a resposta demorar o mesmo tempo.
HASH_FALSO = cifra.hash(secrets.token_urlsafe())
cabecalho = HTTPBearer(auto_error=False)


def normalizar(nome: str) -> str:
    return nome.strip().casefold()


def resumir(token: str) -> str:
    # O token já é aleatório e longo, então um SHA-256 simples basta.
    return hashlib.sha256(token.encode()).hexdigest()


def exigir_token(
    s: Sessao, credencial: Annotated[HTTPAuthorizationCredentials | None, Depends(cabecalho)]
) -> str:
    """Identifica a conta e devolve o resumo do token de uma sessão válida, ou responde 401."""
    if credencial:
        token_hash = resumir(credencial.credentials)
        sessao = s.get(SessaoDeAcesso, token_hash)
        if sessao and sessao.expira_em > datetime.now(UTC):
            identificar(s, sessao.usuario_id)
            return token_hash
    raise HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Entre para continuar", headers={"WWW-Authenticate": "Bearer"}
    )


def conferir_texto(valor: str | SecretStr) -> str | SecretStr:
    """Recusa o que nem o banco nem o Argon2 aceitam: o caractere nulo e pedaços soltos de Unicode."""
    texto = valor.get_secret_value() if isinstance(valor, SecretStr) else valor
    if any(c == "\0" or "\ud800" <= c <= "\udfff" for c in texto):
        raise ValueError("O texto tem um caractere inválido")
    return valor


TextoValido = AfterValidator(conferir_texto)


class NovaConta(BaseModel):
    usuario: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60), TextoValido
    ]
    senha: Annotated[
        SecretStr, StringConstraints(min_length=SENHA_MINIMA, max_length=SENHA_MAXIMA), TextoValido
    ]


class Entrada(BaseModel):
    usuario: Annotated[str, StringConstraints(max_length=200), TextoValido]
    senha: Annotated[SecretStr, StringConstraints(max_length=1000), TextoValido]


class SituacaoDaConta(BaseModel):
    configurada: bool


class Acesso(BaseModel):
    token: str
    expira_em: datetime


def abrir_acesso(s: Session, usuario_id: int) -> Acesso:
    agora = datetime.now(UTC)
    s.execute(delete(SessaoDeAcesso).where(SessaoDeAcesso.expira_em <= agora))
    acesso = Acesso(token=secrets.token_urlsafe(32), expira_em=agora + DURACAO)
    s.add(SessaoDeAcesso(token_hash=resumir(acesso.token), usuario_id=usuario_id, expira_em=acesso.expira_em))
    s.commit()
    return acesso


def registrar_tentativa(s: Session) -> None:
    """Recusa depois de muitas senhas erradas. O limite ainda é do painel todo, e não de cada conta."""
    agora = datetime.now(UTC)
    # Uma por vez, para pedidos simultâneos não passarem do limite.
    s.execute(select(func.pg_advisory_xact_lock(func.hashtext("tentativas_de_entrada"))))
    s.execute(delete(TentativaDeEntrada).where(TentativaDeEntrada.em <= agora - JANELA))
    quantas, primeira = s.execute(
        select(func.count(), func.min(TentativaDeEntrada.em)).select_from(TentativaDeEntrada)
    ).one()
    if quantas >= TENTATIVAS:
        espera = (primeira + JANELA - agora).total_seconds()
        s.commit()
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Muitas tentativas. Espere alguns minutos",
            headers={"Retry-After": str(max(1, ceil(espera)))},
        )
    s.add(TentativaDeEntrada(em=agora))
    s.commit()


JA_TEM_CONTA = HTTPException(status.HTTP_409_CONFLICT, "Este painel já tem uma conta")
rotas = APIRouter(prefix="/api", tags=["conta"])


@rotas.get("/conta")
def situacao_da_conta(s: Sessao) -> SituacaoDaConta:
    """Diz só se a configuração inicial já foi feita."""
    return SituacaoDaConta(configurada=s.scalar(select(Usuario.id).limit(1)) is not None)


@rotas.post("/conta", status_code=status.HTTP_201_CREATED)
def criar_conta(s: Sessao, dados: NovaConta) -> Acesso:
    if s.scalar(select(Usuario.id).limit(1)) is not None:
        raise JA_TEM_CONTA
    nova = Usuario(nome=normalizar(dados.usuario), senha_hash=cifra.hash(dados.senha.get_secret_value()))
    # Uma por vez: de dois pedidos ao mesmo tempo, só o primeiro cria a conta.
    s.execute(select(func.pg_advisory_xact_lock(func.hashtext("criar_conta"))))
    if s.scalar(select(Usuario.id).limit(1)) is not None:
        raise JA_TEM_CONTA
    s.add(nova)
    s.flush()
    usuario_id = nova.id
    acesso = abrir_acesso(s, usuario_id)
    if config.dados_ficticios:
        # Só quem usa os dados de exemplo carrega este módulo.
        from .ficticios.carregar import carregar

        identificar(s, usuario_id)
        try:
            carregar(s)
        except SQLAlchemyError as erro:
            # A conta já existe. Sem os exemplos, o painel só começa vazio.
            s.rollback()
            registro.error("Os dados de exemplo não foram gravados (%s)", type(erro).__name__)
    return acesso


@rotas.post("/sessoes", status_code=status.HTTP_201_CREATED)
def entrar(s: Sessao, dados: Entrada) -> Acesso:
    registrar_tentativa(s)
    usuario = s.scalar(select(Usuario).where(Usuario.nome == normalizar(dados.usuario)))
    senha = dados.senha.get_secret_value()
    try:
        cifra.verify(usuario.senha_hash if usuario else HASH_FALSO, senha)
    except VerifyMismatchError:
        usuario = None
    if usuario is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuário ou senha incorretos")
    s.execute(delete(TentativaDeEntrada))
    if cifra.check_needs_rehash(usuario.senha_hash):
        usuario.senha_hash = cifra.hash(senha)
    return abrir_acesso(s, usuario.id)


@rotas.delete("/sessoes/atual", status_code=status.HTTP_204_NO_CONTENT)
def sair(s: Sessao, token_hash: Annotated[str, Depends(exigir_token)]) -> None:
    s.execute(delete(SessaoDeAcesso).where(SessaoDeAcesso.token_hash == token_hash))
    s.commit()
