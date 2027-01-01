"""Cifra a chave do Garmin e as cópias do banco. A chave de cifragem fica só no .env, fora do banco.

docker compose run --rm --no-deps backend python -m app.cofre   cria uma chave de cifragem
"""

from cryptography.fernet import Fernet, InvalidToken

from .config import config

COMANDO = "docker compose run --rm --no-deps backend python -m app.cofre"


class CofreFechado(Exception):
    """Falta a chave de cifragem, ou ela não é a que cifrou o valor. A mensagem não repete nenhum dos dois."""


def _fernet() -> Fernet:
    chave = config.chave_de_cifragem.get_secret_value().strip()
    if not chave:
        raise CofreFechado("Falta a CHAVE_DE_CIFRAGEM no arquivo .env")
    try:
        return Fernet(chave)
    except ValueError:
        raise CofreFechado("A CHAVE_DE_CIFRAGEM do arquivo .env não é válida") from None


def cifrar_bytes(conteudo: bytes) -> bytes:
    return _fernet().encrypt(conteudo)


def decifrar_bytes(cifrado: bytes) -> bytes:
    try:
        return _fernet().decrypt(cifrado)
    except InvalidToken:
        raise CofreFechado("A CHAVE_DE_CIFRAGEM não é a que cifrou este conteúdo") from None


def cifrar(texto: str) -> bytes:
    return cifrar_bytes(texto.encode())


def decifrar(cifrado: bytes) -> str:
    try:
        return _fernet().decrypt(cifrado).decode()
    except InvalidToken:
        raise CofreFechado("A CHAVE_DE_CIFRAGEM mudou desde que a chave do Garmin foi salva") from None


if __name__ == "__main__":
    print(f"CHAVE_DE_CIFRAGEM={Fernet.generate_key().decode()}")
