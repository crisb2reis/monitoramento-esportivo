"""O plano de um esporte mostra só o escolhido. O outro continua guardado e volta se o plano mudar.

Vale nas rotas que consultam e cadastram. A sincronização, a exportação e a exclusão dos dados alcançam
tudo o que é da conta, em qualquer plano.
"""

from typing import Annotated

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from .banco import Sessao, conta_atual
from .conta import exigir_token
from .modelos import Assinatura

NO_TEXTO = {"corrida": "a corrida", "pedal": "o pedal"}


def esporte_do_plano(s: Session) -> str | None:
    """O único esporte do plano. Vazio quando a conta vê os dois: teste, dois esportes ou sem plano."""
    return s.scalar(select(Assinatura.modalidade).where(Assinatura.usuario_id == conta_atual(s)))


def limitar_ao_plano(s: Sessao, _: Annotated[str, Depends(exigir_token)]) -> None:
    """Daqui em diante, as consultas deste pedido só acham o esporte do plano. O filtro fica em banco.py."""
    s.info["esporte"] = esporte_do_plano(s)


def recusa(esporte: str | None, modalidade: str) -> str | None:
    """Por que um cadastro desta modalidade não entra, ou vazio se ele cabe no plano."""
    if esporte in (None, modalidade):
        return None
    return f"O seu plano inclui só {NO_TEXTO[esporte]}"
