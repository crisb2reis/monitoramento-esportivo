"""Entrada com a conta Google, por OpenID Connect com código de autorização.

O navegador passa pelo Google e volta com um código. A troca do código pela identidade é feita daqui,
com o segredo do cliente. Nada do que o Google envia é guardado, além do identificador da conta.
"""

import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
from typing import Annotated
from urllib.parse import urlencode

import requests
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, SecretStr, StringConstraints
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .banco import Sessao, identificar
from .config import config
from .conta import Acesso, Credencial, abrir_acesso, esquecer_tentativas, sessao_valida
from .modelos import SessaoDeAcesso, Usuario

registro = logging.getLogger(__name__)

RETORNO = "/entrar/google/retorno"
EMISSORES = {"https://accounts.google.com", "accounts.google.com"}
TEMPO_MAXIMO_S = 5
# Diferença aceita entre o relógio daqui e o do Google
TOLERANCIA_S = 60

SEM_CONFIGURACAO = HTTPException(
    status.HTTP_503_SERVICE_UNAVAILABLE, "A entrada com o Google não está configurada neste painel"
)
PEDIDO_INVALIDO = HTTPException(status.HTTP_400_BAD_REQUEST, "A entrada com o Google não foi concluída")
GOOGLE_FORA_DO_AR = HTTPException(status.HTTP_502_BAD_GATEWAY, "O Google não respondeu")
OUTRA_CONTA = HTTPException(status.HTTP_403_FORBIDDEN, "Este painel é de outra conta Google")
FALTA_LIGAR = HTTPException(status.HTTP_409_CONFLICT, "Entre com a senha para ligar a conta ao Google")

rotas = APIRouter(prefix="/api/google", tags=["conta"])


class Inicio(BaseModel):
    # Endereço do Google para onde o navegador vai
    endereco: str
    # Fica só no navegador que começou a entrada, e volta junto com a resposta do Google
    pedido: str


class Resposta(BaseModel):
    pedido: Annotated[SecretStr, StringConstraints(min_length=1, max_length=200)]
    state: Annotated[str, StringConstraints(max_length=200)]
    codigo: Annotated[SecretStr, StringConstraints(min_length=1, max_length=2000)]


def base64url(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).decode().rstrip("=")


def derivar(pedido: str, uso: str) -> str:
    """O state, o nonce e o PKCE saem do mesmo segredo. Ver um deles não revela os outros."""
    return base64url(hmac.digest(pedido.encode(), uso.encode(), "sha256"))


def endereco_de_retorno() -> str:
    # Fixo, e não tirado do pedido: um cabeçalho forjado não muda para onde o código vai.
    return config.endereco_do_painel.rstrip("/") + RETORNO


def exigir_configuracao() -> None:
    if not config.google_configurado:
        raise SEM_CONFIGURACAO


@rotas.post("/inicio")
def comecar() -> Inicio:
    exigir_configuracao()
    pedido = secrets.token_urlsafe(32)
    parametros = {
        "client_id": config.google_client_id,
        "redirect_uri": endereco_de_retorno(),
        "response_type": "code",
        # O Google exige um segundo escopo além do openid. O e-mail não é guardado.
        "scope": "openid email",
        "state": derivar(pedido, "state"),
        "nonce": derivar(pedido, "nonce"),
        "code_challenge": base64url(hashlib.sha256(derivar(pedido, "pkce").encode()).digest()),
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return Inicio(endereco=f"{config.google_url_de_entrada}?{urlencode(parametros)}", pedido=pedido)


def trocar_codigo(codigo: str, verificador: str) -> str:
    """Devolve o token de identidade. Os outros tokens da resposta são descartados."""
    try:
        r = requests.post(
            config.google_url_do_token,
            data={
                "grant_type": "authorization_code",
                "code": codigo,
                "code_verifier": verificador,
                "client_id": config.google_client_id,
                "client_secret": config.google_client_secret.get_secret_value(),
                "redirect_uri": endereco_de_retorno(),
            },
            timeout=TEMPO_MAXIMO_S,
            allow_redirects=False,
        )
        corpo = r.json()
    except requests.RequestException as erro:
        # Inclui uma resposta que não é JSON. O texto do erro não vai para o registro.
        registro.error("Falha ao falar com o Google (%s)", type(erro).__name__)
        raise GOOGLE_FORA_DO_AR from None
    corpo = corpo if isinstance(corpo, dict) else {}
    if r.status_code == 200 and isinstance(corpo.get("id_token"), str):
        return corpo["id_token"]
    if corpo.get("error") in ("invalid_client", "unauthorized_client", "redirect_uri_mismatch"):
        registro.error("O Google recusou a configuração do cliente (%s)", corpo["error"])
        raise SEM_CONFIGURACAO
    registro.warning("O Google não aceitou a entrada (HTTP %d)", r.status_code)
    raise GOOGLE_FORA_DO_AR if r.status_code >= 500 else PEDIDO_INVALIDO


def ler_identidade(token: str, nonce: str) -> str:
    """Confere o token e devolve o sub, o identificador da conta Google, que nunca muda.

    A assinatura não é conferida: o token veio direto do Google, por HTTPS e com o segredo do cliente,
    caso em que a documentação dele dispensa isso. Não use com um token que passou pelo navegador.
    """
    try:
        _, corpo, _ = token.split(".")
        dados = json.loads(base64.urlsafe_b64decode(corpo + "=" * (-len(corpo) % 4)))
        certo = (
            dados["iss"] in EMISSORES
            and dados["aud"] == config.google_client_id
            and dados.get("azp", config.google_client_id) == config.google_client_id
            and dados["exp"] > time.time() - TOLERANCIA_S
            and hmac.compare_digest(dados["nonce"].encode(), nonce.encode())
        )
        sub = dados["sub"]
    except (ValueError, KeyError, TypeError, AttributeError):
        certo, sub = False, None
    if not certo or not isinstance(sub, str) or not 0 < len(sub) <= 255:
        registro.warning("O token de identidade do Google foi recusado")
        raise PEDIDO_INVALIDO
    return sub


@rotas.post("/entrada", status_code=status.HTTP_201_CREATED)
def entrar(s: Sessao, resposta: Resposta, credencial: Credencial) -> Acesso:
    """Entra, liga a conta que ainda usa senha ou cria a primeira conta do painel."""
    exigir_configuracao()
    pedido = resposta.pedido.get_secret_value()
    # Só o navegador que começou a entrada tem o pedido. Sem isto, um link pronto faria alguém entrar
    # na conta de outra pessoa.
    if not hmac.compare_digest(derivar(pedido, "state").encode(), resposta.state.encode(errors="replace")):
        raise PEDIDO_INVALIDO
    token = trocar_codigo(resposta.codigo.get_secret_value(), derivar(pedido, "pkce"))
    sub = ler_identidade(token, derivar(pedido, "nonce"))

    usuario_id = s.scalar(select(Usuario.id).where(Usuario.google_sub == sub))
    if usuario_id is not None:
        return abrir_acesso(s, usuario_id)
    # Quem já entrou com a senha provou que a conta é sua.
    if sessao := sessao_valida(s, credencial):
        return ligar(s, sessao.usuario_id, sub)
    return criar(s, sub)


def ligar(s: Session, usuario_id: int, sub: str) -> Acesso:
    """Troca o usuário e a senha pela conta Google. As sessões abertas com a senha terminam."""
    identificar(s, usuario_id)
    nome = s.scalar(select(Usuario.nome).where(Usuario.id == usuario_id))
    if nome is not None:
        esquecer_tentativas(s, nome)
    usuario = s.scalars(select(Usuario).where(Usuario.id == usuario_id).with_for_update()).one_or_none()
    # Outro pedido pode ter ligado a mesma conta Google agora há pouco. Nesse caso, é só entrar.
    if usuario is None or usuario.google_sub not in (None, sub):
        raise OUTRA_CONTA
    if usuario.google_sub is None:
        usuario.google_sub, usuario.nome, usuario.senha_hash = sub, None, None
        s.execute(delete(SessaoDeAcesso).where(SessaoDeAcesso.usuario_id == usuario_id))
    s.commit()
    identificar(s, None)
    return abrir_acesso(s, usuario_id)


def criar(s: Session, sub: str) -> Acesso:
    """O cadastro só abre a primeira conta."""
    # Uma por vez: de dois pedidos ao mesmo tempo, só o primeiro cria a conta.
    s.execute(select(func.pg_advisory_xact_lock(func.hashtext("criar_conta"))))
    contas = s.execute(select(Usuario.id, Usuario.google_sub)).all()
    for conta in contas:
        if conta.google_sub == sub:  # Criada pelo outro pedido, da mesma pessoa
            return abrir_acesso(s, conta.id)
    if contas:
        raise FALTA_LIGAR if any(c.google_sub is None for c in contas) else OUTRA_CONTA
    nova = Usuario(google_sub=sub)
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
