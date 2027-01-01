"""Acesso ao Garmin pelo cliente oficial. Só leitura."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import requests
from garmin_personal_api import (
    GarminPersonalApiClient,
    GarminPersonalApiError,
    HttpError,
    PersonalApiAuthenticator,
)

from .erros import ChaveRecusada, ErroDoGarmin, GarminIndisponivel, LimiteAtingido

ESPERA_S = 15
ENDERECO = "personal.connectapi.garmin.com"


def explicar(erro: HttpError) -> str:
    """Mensagem sem a resposta original, que pode trazer dados pessoais."""
    if erro.status_code in (401, 403):
        motivo = ChaveRecusada.padrao
    elif erro.status_code == 429:
        motivo = LimiteAtingido.padrao
    else:
        motivo = ErroDoGarmin.padrao
    return f"{motivo} (código {erro.status_code})"


def motivo(erro: Exception) -> str:
    """Por que não veio uma resposta que sirva, e o que fazer. Não repete o texto do erro original."""
    if isinstance(erro, requests.exceptions.SSLError):
        return (
            "a conexão segura com o Garmin falhou. Um antivírus, uma VPN ou a rede da empresa pode estar "
            f"inspecionando as conexões. Libere o endereço {ENDERECO} neles ou tente em outra rede"
        )
    if isinstance(erro, requests.Timeout):
        return (
            f"o Garmin não respondeu em {ESPERA_S} segundos. Ele pode estar fora do ar, ou um firewall ou "
            "uma VPN pode estar bloqueando. Tente de novo em alguns minutos ou em outra rede"
        )
    if isinstance(erro, requests.ConnectionError):
        if "NameResolutionError" in str(erro):
            return (
                f"o painel não encontrou o endereço {ENDERECO}. Confira a internet do computador em que o "
                "painel roda, desligue a VPN e reinicie o Docker"
            )
        return (
            f"o painel não conseguiu se conectar a {ENDERECO}. Confira a internet do computador em que o "
            "painel roda e se um firewall, um proxy ou uma VPN bloqueia esse endereço"
        )
    # O perfil vem em JSON. Os outros erros do cliente oficial são do token, que vem antes dele.
    do_perfil = isinstance(erro, requests.exceptions.JSONDecodeError)
    etapa = "ao ler o perfil" if do_perfil else "ao trocar a chave"
    return (
        f"{etapa}, veio uma resposta que o painel não entende. Pode ser uma página de bloqueio da rede "
        "ou uma falha do Garmin. Tente de novo em alguns minutos ou em outra rede"
    )


@contextmanager
def conectar(chave: str) -> Iterator[GarminPersonalApiClient]:
    # O cliente oficial sempre grava o token em disco. Aqui ele vai para uma pasta apagada ao terminar.
    with TemporaryDirectory() as pasta:
        cofre_do_token = Path(pasta) / "token.json"
        with PersonalApiAuthenticator(
            bearer_token_cache_file=cofre_do_token, timeout=ESPERA_S
        ) as autenticador:
            try:
                token = autenticador.obtain_token(chave)
            except HttpError as erro:
                if erro.status_code in (401, 403):
                    raise ChaveRecusada(explicar(erro)) from None
                raise
        with GarminPersonalApiClient(token.access_token, timeout=ESPERA_S) as cliente:
            yield cliente


def conferir(cliente: GarminPersonalApiClient) -> None:
    """Consulta simples, que falha se a chave não valer."""
    try:
        cliente.get_user_profile_settings()
    except HttpError as erro:
        if erro.status_code in (401, 403):
            raise ChaveRecusada(explicar(erro)) from None
        raise


def testar(chave: str) -> None:
    """Troca a chave por um token e faz uma consulta simples."""
    try:
        with conectar(chave) as cliente:
            conferir(cliente)
    except HttpError as erro:
        raise GarminIndisponivel(explicar(erro)) from None
    except (GarminPersonalApiError, requests.RequestException) as erro:
        raise GarminIndisponivel(motivo(erro)) from None
