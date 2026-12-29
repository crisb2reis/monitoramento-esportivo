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


def explicar(erro: HttpError) -> str:
    """Mensagem sem a resposta original, que pode trazer dados pessoais."""
    if erro.status_code in (401, 403):
        motivo = ChaveRecusada.padrao
    elif erro.status_code == 429:
        motivo = LimiteAtingido.padrao
    else:
        motivo = ErroDoGarmin.padrao
    return f"{motivo} (código {erro.status_code})"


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
    except (GarminPersonalApiError, requests.RequestException):
        raise GarminIndisponivel("o Garmin não respondeu") from None
