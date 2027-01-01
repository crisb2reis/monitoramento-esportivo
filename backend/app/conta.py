"""Sessões, saída e a entrada com senha das contas que ainda não foram ligadas ao Google (google.py)."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from math import ceil
from typing import Annotated, Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AfterValidator, BaseModel, SecretStr, StringConstraints
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from .banco import Sessao, conta_atual, identificar
from .config import config
from .modelos import SessaoDeAcesso, TentativaDeEntrada, Usuario

DURACAO = timedelta(days=30)
SENHA_MINIMA = 10
SENHA_MAXIMA = 128
TENTATIVAS = 10
# De todas as contas somadas. Cada conferência de senha custa processamento, e inventar nomes não tem fim.
TENTATIVAS_NO_PAINEL = 100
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


def resumir_nome(nome: str) -> str:
    """Só para comparar. O nome digitado não é guardado: pode ser uma senha no campo errado."""
    return hashlib.sha256(normalizar(nome).encode()).hexdigest()


Credencial = Annotated[HTTPAuthorizationCredentials | None, Depends(cabecalho)]


SEM_SESSAO = HTTPException(
    status.HTTP_401_UNAUTHORIZED, "Entre para continuar", headers={"WWW-Authenticate": "Bearer"}
)
SUSPENSA = HTTPException(status.HTTP_423_LOCKED, "O acesso desta conta está suspenso")


def sessao_valida(s: Session, credencial: HTTPAuthorizationCredentials | None) -> SessaoDeAcesso | None:
    if credencial is None:
        return None
    return s.scalar(
        select(SessaoDeAcesso)
        .join(Usuario, Usuario.id == SessaoDeAcesso.usuario_id)
        .where(
            SessaoDeAcesso.token_hash == resumir(credencial.credentials),
            SessaoDeAcesso.expira_em > datetime.now(UTC),
            Usuario.suspensa_em.is_(None),
        )
    )


def exigir_token(s: Sessao, credencial: Credencial) -> str:
    """Identifica a conta e devolve o resumo do token de uma sessão válida, ou responde 401."""
    if sessao := sessao_valida(s, credencial):
        token_hash = sessao.token_hash
        identificar(s, sessao.usuario_id)
        return token_hash
    raise SEM_SESSAO


def exigir_admin(s: Sessao, credencial: Credencial) -> int:
    """Devolve o número da conta do administrador, sem identificá-la: ele lida com as contas de todos."""
    sessao = sessao_valida(s, credencial)
    if sessao is None:
        raise SEM_SESSAO
    if not s.scalar(select(Usuario.admin).where(Usuario.id == sessao.usuario_id)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Só o administrador pode ver os clientes")
    return sessao.usuario_id


def conferir_texto(valor: str | SecretStr) -> str | SecretStr:
    """Recusa o que nem o banco nem o Argon2 aceitam: o caractere nulo e pedaços soltos de Unicode."""
    texto = valor.get_secret_value() if isinstance(valor, SecretStr) else valor
    if any(c == "\0" or "\ud800" <= c <= "\udfff" for c in texto):
        raise ValueError("O texto tem um caractere inválido")
    return valor


TextoValido = AfterValidator(conferir_texto)


class Entrada(BaseModel):
    usuario: Annotated[str, StringConstraints(max_length=200), TextoValido]
    senha: Annotated[SecretStr, StringConstraints(max_length=1000), TextoValido]


class SituacaoDaConta(BaseModel):
    configurada: bool
    # Alguma conta ainda entra com senha e precisa ser ligada ao Google
    com_senha: bool
    # Uma conta Google nova pode criar a própria conta
    cadastro_aberto: bool
    # O painel tem o cliente do Google nas variáveis de ambiente
    google: bool
    # Já dá para assinar um plano
    cobranca: bool


class Perfil(BaseModel):
    # Vazio: a pessoa não informou, ou prefere não dizer
    sexo: Literal["feminino", "masculino", "outro"] | None


class MinhaConta(Perfil):
    admin: bool
    # Ainda entra com senha e precisa ser ligada ao Google
    com_senha: bool


class Acesso(BaseModel):
    token: str
    expira_em: datetime


def abrir_acesso(s: Session, usuario_id: int, email: str | None = None) -> Acesso:
    agora = datetime.now(UTC)
    # O UPDATE espera uma suspensão em andamento e então não acha mais a conta.
    novos = {"ultima_entrada_em": agora} | ({"email": email} if email else {})
    conta = update(Usuario).where(Usuario.id == usuario_id, Usuario.suspensa_em.is_(None))
    if not s.execute(conta.values(**novos)).rowcount:
        raise SUSPENSA
    s.execute(delete(SessaoDeAcesso).where(SessaoDeAcesso.expira_em <= agora))
    acesso = Acesso(token=secrets.token_urlsafe(32), expira_em=agora + DURACAO)
    s.add(SessaoDeAcesso(token_hash=resumir(acesso.token), usuario_id=usuario_id, expira_em=acesso.expira_em))
    s.commit()
    return acesso


def registrar_tentativa(s: Session, nome: str) -> None:
    """Recusa depois de muitas senhas erradas para o mesmo nome, exista a conta ou não."""
    agora = datetime.now(UTC)
    # Uma por vez, para pedidos simultâneos não passarem do limite.
    s.execute(select(func.pg_advisory_xact_lock(func.hashtext("tentativas_de_entrada"))))
    s.execute(delete(TentativaDeEntrada).where(TentativaDeEntrada.em <= agora - JANELA))
    resumo = resumir_nome(nome)
    todas = s.execute(
        select(TentativaDeEntrada.em, TentativaDeEntrada.nome_hash).order_by(TentativaDeEntrada.em)
    ).all()
    deste_nome = [t.em for t in todas if t.nome_hash == resumo]
    # A espera acaba quando a mais antiga sai da janela.
    esperas = []
    if len(deste_nome) >= TENTATIVAS:
        esperas.append(deste_nome[0] + JANELA - agora)
    if len(todas) >= TENTATIVAS_NO_PAINEL:
        esperas.append(todas[0].em + JANELA - agora)
    if esperas:
        espera = max(esperas).total_seconds()
        s.commit()
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Muitas tentativas. Espere alguns minutos",
            headers={"Retry-After": str(max(1, ceil(espera)))},
        )
    s.add(TentativaDeEntrada(em=agora, nome_hash=resumo))
    s.commit()


def esquecer_tentativas(s: Session, nome: str) -> None:
    """Chame antes de bloquear ou mudar a conta: todos seguem esta ordem, para ninguém travar."""
    s.execute(delete(TentativaDeEntrada).where(TentativaDeEntrada.nome_hash == resumir_nome(nome)))


SENHA_ERRADA = HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuário ou senha incorretos")
rotas = APIRouter(prefix="/api", tags=["conta"])


@rotas.get("/conta")
def situacao_da_conta(s: Sessao) -> SituacaoDaConta:
    """O que a tela de entrada precisa mostrar."""
    com_senha = s.scalar(select(Usuario.id).where(Usuario.google_sub.is_(None)).limit(1)) is not None
    com_google = s.scalar(select(Usuario.id).where(Usuario.google_sub.is_not(None)).limit(1)) is not None
    return SituacaoDaConta(
        configurada=com_senha or com_google,
        com_senha=com_senha,
        cadastro_aberto=com_google or not com_senha,
        google=config.google_configurado,
        cobranca=config.cobranca_ligada,
    )


@rotas.get("/eu", dependencies=[Depends(exigir_token)])
def minha_conta(s: Sessao) -> MinhaConta:
    usuario = s.execute(
        select(Usuario.admin, Usuario.google_sub, Usuario.sexo).where(Usuario.id == conta_atual(s))
    ).one_or_none()
    if usuario is None:  # Apagada agora, em outra janela
        raise SEM_SESSAO
    return MinhaConta(admin=usuario.admin, com_senha=usuario.google_sub is None, sexo=usuario.sexo)


@rotas.put("/eu", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(exigir_token)])
def mudar_perfil(s: Sessao, perfil: Perfil) -> None:
    s.execute(update(Usuario).where(Usuario.id == conta_atual(s)).values(sexo=perfil.sexo))
    s.commit()


@rotas.post("/sessoes", status_code=status.HTTP_201_CREATED)
def entrar(s: Sessao, dados: Entrada) -> Acesso:
    """Só para contas ainda não ligadas ao Google. Depois de ligar, elas não têm mais senha."""
    registrar_tentativa(s, dados.usuario)
    usuario = s.scalar(select(Usuario).where(Usuario.nome == normalizar(dados.usuario)))
    senha = dados.senha.get_secret_value()
    try:
        cifra.verify(usuario.senha_hash if usuario else HASH_FALSO, senha)
    except VerifyMismatchError:
        usuario = None
    if usuario is None:
        raise SENHA_ERRADA
    esquecer_tentativas(s, usuario.nome)
    # A conta pode ter sido ligada ao Google, ou a senha trocada, durante a conferência.
    agora = select(Usuario.senha_hash).where(Usuario.id == usuario.id).with_for_update(key_share=True)
    if s.scalar(agora) != usuario.senha_hash:
        raise SENHA_ERRADA
    if cifra.check_needs_rehash(usuario.senha_hash):
        usuario.senha_hash = cifra.hash(senha)
    return abrir_acesso(s, usuario.id)


@rotas.delete("/sessoes/atual", status_code=status.HTTP_204_NO_CONTENT)
def sair(s: Sessao, token_hash: Annotated[str, Depends(exigir_token)]) -> None:
    s.execute(delete(SessaoDeAcesso).where(SessaoDeAcesso.token_hash == token_hash))
    s.commit()
