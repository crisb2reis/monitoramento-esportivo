from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from .config import config

motor = create_engine(config.database_url, pool_pre_ping=True)


def abrir_sessao() -> Iterator[Session]:
    with Session(motor) as sessao:
        yield sessao


Sessao = Annotated[Session, Depends(abrir_sessao)]
