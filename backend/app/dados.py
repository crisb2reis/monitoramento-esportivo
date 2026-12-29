"""Exportar e apagar tudo o que é da pessoa."""

from datetime import UTC, datetime
from typing import Annotated

from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, HTTPException, Response
from pydantic import AfterValidator, BaseModel, SecretStr
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import conta
from .banco import Instante, Sessao
from .gravacao import travar_atividades
from .modelos import (
    Atividade,
    Base,
    ConexaoGarmin,
    Hrv,
    Marca,
    Mes,
    Meta,
    Noite,
    Prova,
    ResumoDiario,
    TreinoPlanejado,
    Usuario,
    Volta,
)

GARMIN = "Garmin"
TREINO = "Garmin ou arquivo enviado por você, como diz a coluna origem de atividades"
CALCULADO = "Calculado pelo painel com dados do Garmin ou do arquivo enviado"
VOCE = "Cadastrado por você"

# Nome no arquivo, tabela e de onde vem. A chave do Garmin, a senha e as sessões ficam de fora.
EXPORTADAS = {
    "noites": (Noite, GARMIN),
    "hrv": (Hrv, GARMIN),
    "resumos_diarios": (ResumoDiario, GARMIN),
    "meses": (Mes, GARMIN),
    "atividades": (Atividade, TREINO),
    "voltas": (Volta, TREINO),
    "melhores_marcas": (Marca, CALCULADO),
    "provas": (Prova, VOCE),
    "metas": (Meta, VOCE),
    "treinos_planejados": (TreinoPlanejado, VOCE),
}


class DadosExportados(BaseModel):
    formato: int = 1
    exportado_em: datetime
    # A Garmin pede que a fonte acompanhe os dados, também fora do painel.
    fonte: str = (
        "Garmin e arquivos enviados por você. Os campos citados em 'calculados' vêm de contas do painel"
    )
    tabelas: dict[str, dict]


class Confirmacao(BaseModel):
    senha: Annotated[SecretStr, AfterValidator(conta.conferir_texto)]


rotas = APIRouter(prefix="/api/dados", tags=["dados"])


def linhas(s: Session, tabela: type) -> list[dict]:
    colunas = tabela.__table__.columns
    consulta = select(*colunas).order_by(*tabela.__table__.primary_key)
    if "origem" in colunas:
        consulta = consulta.where(colunas.origem != "ficticio")
    elif "atividade_id" in colunas:
        consulta = consulta.join(Atividade).where(Atividade.origem != "ficticio")
    return [dict(x._mapping) for x in s.execute(consulta)]


@rotas.get("")
def exportar(s: Instante) -> DadosExportados:
    """Tudo o que é da pessoa, sem os dados fictícios."""
    return DadosExportados(
        exportado_em=datetime.now(UTC),
        tabelas={
            nome: {"fonte": fonte, "linhas": linhas(s, tabela)}
            for nome, (tabela, fonte) in EXPORTADAS.items()
        },
    )


@rotas.delete("", status_code=204)
def apagar_tudo(s: Sessao, confirmacao: Confirmacao) -> Response:
    """Deixa o banco como novo, sem a conta. As cópias de backup são arquivos e não mudam."""
    conta.registrar_tentativa(s)
    # Bloqueada, para uma chave que está sendo cadastrada agora não entrar no banco já vazio.
    usuario = s.scalars(select(Usuario).with_for_update()).one()
    try:
        conta.cifra.verify(usuario.senha_hash, confirmacao.senha.get_secret_value())
    except VerifyMismatchError:
        raise HTTPException(403, "Senha incorreta") from None
    # A conexão sai primeiro: espera a gravação em andamento e impede que a sincronização grave depois.
    s.execute(delete(ConexaoGarmin))
    # Um treino pode estar sendo excluído agora, em outra janela.
    travar_atividades(s)
    for tabela in reversed(Base.metadata.sorted_tables):
        s.execute(delete(tabela))
    s.commit()
    return Response(status_code=204)
