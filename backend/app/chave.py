"""Chave do Garmin: cadastro, aviso de vencimento e desconexão. Nenhuma resposta traz a chave."""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import AfterValidator, BaseModel, SecretStr
from sqlalchemy import delete, exists, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from . import cofre
from .banco import Sessao, conta_atual, identificar
from .datas import dia_local, hoje
from .modelos import ConexaoGarmin, Importado, Progresso, Sincronizacao, Usuario

AVISAR_COM = 30
DESTACAR_COM = 7
# O Garmin oferece no máximo 1 ano.
VALIDADE_MAXIMA = 366
CHAVE_MAXIMA = 4096

Estado = Literal["desconectado", "ativa", "vence_em_breve", "ultimos_dias", "vencida", "recusada", "ilegivel"]


def limpar_chave(chave: SecretStr) -> SecretStr:
    texto = chave.get_secret_value().strip()
    # Fora disso, ela não caberia no cabeçalho do pedido e o erro mostraria o texto dela.
    if not (0 < len(texto) <= CHAVE_MAXIMA and texto.isascii() and texto.isprintable() and " " not in texto):
        raise ValueError("A chave tem caracteres que o Garmin não usa")
    return SecretStr(texto)


def conferir_vencimento(dia: date) -> date:
    if not hoje() <= dia <= hoje() + timedelta(days=VALIDADE_MAXIMA):
        raise ValueError("O vencimento precisa estar entre hoje e daqui a 1 ano")
    return dia


class NovaChave(BaseModel):
    chave: Annotated[SecretStr, AfterValidator(limpar_chave)]
    vence_em: Annotated[date, AfterValidator(conferir_vencimento)]


class SituacaoDoGarmin(BaseModel):
    estado: Estado
    cadastrada_em: date | None
    vence_em: date | None
    dias_restantes: int | None
    tem_dados: bool


def estado(vence_em: date, recusada: bool, dia: date) -> Estado:
    """A chave ainda vale no dia do vencimento."""
    dias = (vence_em - dia).days
    if dias < 0:
        return "vencida"
    if recusada:
        return "recusada"
    if dias <= DESTACAR_COM:
        return "ultimos_dias"
    return "vence_em_breve" if dias <= AVISAR_COM else "ativa"


def situacao(s: Session) -> SituacaoDoGarmin:
    # Importado conhece todas as tabelas com dados do Garmin ou fictícios.
    tem_dados = any(
        s.scalar(select(exists().where(t.origem != "ficticio"))) for t in Importado.__subclasses__()
    )
    c = conexao(s)
    if c is None:
        return SituacaoDoGarmin(
            estado="desconectado", cadastrada_em=None, vence_em=None, dias_restantes=None, tem_dados=tem_dados
        )
    atual = estado(c.vence_em, c.recusada_em is not None, hoje())
    try:
        cofre.decifrar(c.chave_cifrada)
    except cofre.CofreFechado:
        atual = "ilegivel"
    return SituacaoDoGarmin(
        estado=atual,
        cadastrada_em=dia_local(c.cadastrada_em),
        vence_em=c.vence_em,
        dias_restantes=(c.vence_em - hoje()).days,
        tem_dados=tem_dados,
    )


def conexao(s: Session, **opcoes) -> ConexaoGarmin | None:
    return s.get(ConexaoGarmin, conta_atual(s), **opcoes)


def unica_conectada(s: Session) -> int | None:
    """A conta a usar nos comandos do terminal, que servem a painéis de uma pessoa só."""
    contas = []
    for conta in s.scalars(select(Usuario.id)).all():
        # O banco só mostra a conexão de uma conta por vez.
        identificar(s, conta)
        if conexao(s):
            contas.append(conta)
    identificar(s, None)
    if len(contas) > 1:
        raise SystemExit("Este comando só funciona em um painel com uma única conta conectada.")
    return contas[0] if contas else None


def chave_salva(s: Session) -> str | None:
    """A chave pronta para uso, ou None com o Garmin desconectado."""
    c = conexao(s)
    return cofre.decifrar(c.chave_cifrada) if c else None


def registrar_resposta(s: Session, chave: str, recusada: bool) -> None:
    """Guarda se o Garmin aceitou a chave usada. Não altera uma chave cadastrada nesse meio-tempo."""
    c = conexao(s, with_for_update=True, populate_existing=True)
    if c and cofre.decifrar(c.chave_cifrada) == chave:
        c.recusada_em = datetime.now(UTC) if recusada else None
    s.commit()


def como_resolver(s: Session) -> str:
    """Só quem instalou o painel tem o arquivo .env. Para os clientes, o comando não serviria."""
    if not s.scalar(select(Usuario.admin).where(Usuario.id == conta_atual(s))):
        return "Quem resolve é o administrador do painel. Fale com ele"
    return (
        "Se você já teve uma, coloque a mesma de volta, porque só ela abre os backups antigos. Se não, rode "
        f"na pasta do projeto, onde fica o docker-compose.yml, o comando {cofre.COMANDO} e copie a linha "
        "que aparecer para o arquivo .env dessa pasta, no lugar da linha CHAVE_DE_CIFRAGEM. Se não houver "
        ".env, crie um como cópia do .env.example. Depois rode docker compose up -d e cadastre a chave do "
        "Garmin de novo"
    )


rotas = APIRouter(prefix="/api/garmin", tags=["garmin"])


@rotas.get("")
def ver_conexao(s: Sessao) -> SituacaoDoGarmin:
    return situacao(s)


@rotas.post("")
def cadastrar_chave(s: Sessao, dados: NovaChave) -> SituacaoDoGarmin:
    """Testa a chave e só então a guarda, cifrada. Uma nova substitui a anterior e mantém os dados."""
    # Só esta ação usa o Garmin. As telas não o carregam nem dependem dele.
    from .garmin.conexao import testar
    from .garmin.erros import ChaveRecusada, ErroDoGarmin

    chave = dados.chave.get_secret_value()
    try:
        cifrada = cofre.cifrar(chave)
    except cofre.CofreFechado as erro:
        raise HTTPException(503, f"{erro}. {como_resolver(s)}") from None
    try:
        testar(chave)
    except ChaveRecusada:
        raise HTTPException(
            400, "O Garmin recusou a chave. Confira se copiou ela inteira e se ainda está na validade"
        ) from None
    except ErroDoGarmin as erro:
        raise HTTPException(502, f"Não deu para testar a chave: {erro}. Nada foi alterado") from None
    # A conta pode ter sido apagada durante o teste, que leva alguns segundos.
    eu = conta_atual(s)
    if s.scalar(select(Usuario.id).where(Usuario.id == eu).with_for_update(read=True)) is None:
        raise HTTPException(401, "Entre para continuar")
    novos = {
        "chave_cifrada": cifrada,
        "vence_em": dados.vence_em,
        "cadastrada_em": datetime.now(UTC),
        "recusada_em": None,
    }
    s.execute(
        insert(ConexaoGarmin)
        .values(usuario_id=eu, **novos)
        .on_conflict_do_update(index_elements=["usuario_id"], set_=novos)
    )
    # Com outra chave, o Garmin pode aceitar dias que antes recusava.
    s.execute(update(Progresso).values(recusas=0))
    s.commit()
    return situacao(s)


@rotas.delete("")
def desconectar(s: Sessao, dados: Literal["manter", "apagar"]) -> SituacaoDoGarmin:
    """Remove a chave. Com dados=apagar, remove também tudo o que foi importado do Garmin."""
    s.execute(delete(ConexaoGarmin))
    if dados == "apagar":
        for tabela in Importado.__subclasses__():
            s.execute(delete(tabela).where(tabela.origem != "ficticio"))
        s.execute(delete(Sincronizacao))
        s.execute(delete(Progresso))
    s.commit()
    return situacao(s)
