"""Exportar e apagar tudo o que é da pessoa."""

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from . import conta
from .banco import Instante, Sessao, conta_atual, identificar
from .gravacao import travar_atividades
from .modelos import (
    Atividade,
    ConexaoGarmin,
    Hrv,
    Marca,
    Mes,
    Meta,
    Noite,
    Pagamento,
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
PAGAMENTO = "Registrado pelo painel quando você pagou pelo Mercado Pago"

# Nome no arquivo, tabela e de onde vem. A chave do Garmin e as sessões ficam de fora.
# Da conta, só vai o perfil.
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
    "pagamentos": (Pagamento, PAGAMENTO),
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
    # Escrito pela pessoa, para nada ser apagado por um clique errado
    confirmacao: Literal["APAGAR TUDO"]


rotas = APIRouter(prefix="/api/dados", tags=["dados"])


def linhas(s: Session, tabela: type) -> list[dict]:
    # Todos são da mesma conta, então o número dela não diz nada à pessoa.
    nomes = [c.key for c in tabela.__table__.columns if c.key != "usuario_id"]
    chave = [getattr(tabela, c.key) for c in tabela.__table__.primary_key]
    consulta = select(*(getattr(tabela, n) for n in nomes)).order_by(*chave)
    if "origem" in nomes:
        consulta = consulta.where(tabela.origem != "ficticio")
    elif "atividade_id" in nomes:
        consulta = consulta.join(Atividade).where(Atividade.origem != "ficticio")
    return [dict(x._mapping) for x in s.execute(consulta)]


@rotas.get("")
def exportar(s: Instante, da_entrada: Sessao) -> DadosExportados:
    """Tudo o que é da pessoa, sem os dados fictícios."""
    # A conta foi conferida na outra sessão do banco, a que leu o token.
    eu = conta_atual(da_entrada)
    identificar(s, eu)
    sexo = s.scalar(select(Usuario.sexo).where(Usuario.id == eu))
    return DadosExportados(
        exportado_em=datetime.now(UTC),
        tabelas={"perfil": {"fonte": VOCE, "linhas": [{"sexo": sexo}] if sexo else []}}
        | {
            nome: {"fonte": fonte, "linhas": linhas(s, tabela)}
            for nome, (tabela, fonte) in EXPORTADAS.items()
        },
    )


@rotas.delete("", status_code=204)
def apagar_tudo(s: Sessao, _: Confirmacao) -> Response:
    """Apaga a conta e tudo o que é dela, sem tocar nas outras. As cópias de backup não mudam."""
    eu = conta_atual(s)
    # Sem administrador, ninguém mais cuidaria dos clientes. As outras contas só aparecem sem a identificação.
    identificar(s, None)
    admin = s.scalar(select(Usuario.admin).where(Usuario.id == eu))
    if admin:
        # A mesma trava de quem cria uma conta: um cadastro em andamento termina antes da conferência.
        s.execute(select(func.pg_advisory_xact_lock(func.hashtext("criar_conta"))))
    if admin and s.scalar(select(Usuario.id).where(Usuario.id != eu).limit(1)) is not None:
        raise HTTPException(409, "O painel ainda tem clientes. A conta do administrador é a última a sair")
    identificar(s, eu)
    nome = s.scalar(select(Usuario.nome).where(Usuario.id == eu))
    if nome is not None:
        conta.esquecer_tentativas(s, nome)
    # Bloqueada, para uma chave que está sendo cadastrada agora não entrar no banco já vazio.
    # key_share: a sincronização e uma entrada em andamento terminam, em vez de travar com esta.
    bloqueada = select(Usuario).where(Usuario.id == eu).with_for_update(key_share=True)
    usuario = s.scalars(bloqueada).one()
    # A conexão sai primeiro: espera a gravação em andamento e impede que a sincronização grave depois.
    s.execute(delete(ConexaoGarmin))
    # Um treino pode estar sendo excluído agora, em outra janela.
    travar_atividades(s)
    # O restante sai junto com a conta, pelas chaves estrangeiras.
    s.execute(delete(Usuario).where(Usuario.id == usuario.id))
    s.commit()
    return Response(status_code=204)
