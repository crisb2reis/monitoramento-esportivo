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

ESPERA_S = 15


class ErroDoGarmin(Exception):
    """A mensagem é em linguagem simples, sem a chave nem a resposta do Garmin."""


class ChaveRecusada(ErroDoGarmin):
    """O Garmin não aceitou a chave: está errada, venceu ou foi removida lá."""


class GarminIndisponivel(ErroDoGarmin):
    """O Garmin não respondeu como esperado. A chave pode estar certa."""


def explicar(erro: HttpError) -> str:
    """Mensagem sem a resposta original, que pode trazer dados pessoais."""
    if erro.status_code in (401, 403):
        motivo = "o Garmin recusou a chave. Confira se ela está correta e dentro da validade"
    elif erro.status_code == 429:
        motivo = "o Garmin pediu para reduzir o ritmo. Espere alguns minutos e tente de novo"
    else:
        motivo = "o Garmin respondeu com erro"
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
