"""Acesso ao Garmin pelo cliente oficial. Só leitura, e desligado enquanto não houver chave."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from garmin_personal_api import GarminPersonalApiClient, HttpError, PersonalApiAuthenticator

from ..config import Config

DESLIGADO = (
    "Garmin desligado: nenhuma chave encontrada. "
    "Copie .env.example para .env e cole a sua chave em GARMIN_PERSONAL_API_KEY."
)


class GarminDesligado(Exception):
    def __init__(self) -> None:
        super().__init__(DESLIGADO)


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
def conectar(config: Config) -> Iterator[GarminPersonalApiClient]:
    chave = config.garmin_personal_api_key.get_secret_value().strip()
    if not chave:
        raise GarminDesligado
    # O cliente oficial sempre grava o token em disco. Aqui ele vai para uma pasta apagada ao terminar.
    with TemporaryDirectory() as pasta:
        with PersonalApiAuthenticator(bearer_token_cache_file=Path(pasta) / "token.json") as autenticador:
            token = autenticador.obtain_token(chave)
        with GarminPersonalApiClient(token.access_token) as cliente:
            yield cliente
