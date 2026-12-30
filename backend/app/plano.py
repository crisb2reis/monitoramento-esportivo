"""O que o plano libera: as telas de dados, enquanto está em dia, e um esporte ou os dois.

Vale nas rotas que consultam e cadastram. A sincronização, a exportação e a exclusão dos dados alcançam
tudo o que é da conta, em qualquer plano e também com ele vencido.
"""

from typing import Annotated

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import datas
from .banco import Sessao, conta_atual
from .conta import exigir_token
from .modelos import Assinatura, Usuario

NO_TEXTO = {"corrida": "a corrida", "pedal": "o pedal"}
FORA_DE_DIA = HTTPException(
    status.HTTP_402_PAYMENT_REQUIRED, "O seu plano não está mais valendo. Renove para voltar a usar as telas"
)


def em_dia(a) -> bool:
    return a is not None and a.situacao == "ativa" and (a.valida_ate is None or a.valida_ate >= datas.hoje())


def bloqueada(s: Session) -> bool:
    """Se a conta perdeu as telas de dados. Nunca o administrador nem quem não tem plano: para tirar o acesso
    de uma conta sem plano existe a suspensão."""
    consulta = (
        select(Usuario.admin, Assinatura.situacao, Assinatura.valida_ate)
        .join(Assinatura, Assinatura.usuario_id == Usuario.id)
        .where(Usuario.id == conta_atual(s))
    )
    a = s.execute(consulta).one_or_none()
    return a is not None and not a.admin and not em_dia(a)


def exigir_em_dia(s: Sessao, _: Annotated[str, Depends(exigir_token)]) -> None:
    """Conferido a cada pedido: pagar, ou o administrador mudar o prazo, vale na hora."""
    if bloqueada(s):
        raise FORA_DE_DIA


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
