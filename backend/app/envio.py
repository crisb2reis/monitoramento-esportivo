"""Treinos enviados pela pessoa em arquivo FIT. O arquivo é lido na memória e nunca guardado."""

import logging
from datetime import UTC, datetime, timedelta
from io import BytesIO
from typing import TYPE_CHECKING, Annotated
from zipfile import ZipFile

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import datas
from .banco import Sessao
from .config import config
from .gravacao import gravar, tirar_ficticios
from .modelos import Atividade, Marca, Usuario, Volta
from .rotas import Id

if TYPE_CHECKING:
    from .garmin.fit import Arquivo

registro = logging.getLogger(__name__)

ORIGEM = "arquivo"
# Dez horas de treino ocupam menos de 5 MB. O frontend tem o mesmo limite em lib/entrada.ts.
TAMANHO_MAXIMO = 10 * 1024 * 1024
MODALIDADES = {"running": "corrida", "cycling": "pedal", "e_biking": "pedal"}
NOMES = {"corrida": "Corrida", "pedal": "Pedal"}
NOME_MAXIMO = 80
# O relógio e o Garmin Connect podem arredondar o começo de um jeito diferente.
MESMO_TREINO = timedelta(minutes=1)
# O relógio marca 1989 enquanto não acerta a hora.
PRIMEIRO_ANO = 2000

NAO_E_FIT = 'Este arquivo não é um FIT. No Garmin Connect, abra o treino e use "Exportar original"'
GRANDE = "O arquivo passa de 10 MB. O de um treino costuma ter menos de 5 MB"
INCOMPLETO = "O arquivo está incompleto ou corrompido. Exporte de novo"


class Enviada(BaseModel):
    id: int


async def corpo(pedido: Request) -> bytes:
    """Para de ler assim que passa do limite, sem confiar no tamanho anunciado."""
    lido = bytearray()
    async for parte in pedido.stream():
        lido += parte
        if len(lido) > TAMANHO_MAXIMO:
            raise HTTPException(413, GRANDE)
    if not lido:
        raise HTTPException(422, "Escolha um arquivo .fit ou .zip")
    return bytes(lido)


def tirar_do_pacote(conteudo: bytes) -> bytes:
    """O Garmin Connect entrega o arquivo original dentro de um .zip."""
    from .garmin import fit

    if not conteudo.startswith(b"PK"):
        return conteudo
    try:
        with ZipFile(BytesIO(conteudo)) as pacote:
            tamanhos = [i.file_size for i in pacote.infolist() if i.filename.lower().endswith(".fit")]
    except Exception:
        # Um pacote corrompido falha de muitas formas, como em fit.abrir_zip.
        raise HTTPException(422, "O arquivo .zip não pôde ser aberto. Exporte de novo") from None
    if len(tamanhos) != 1:
        quantos = "mais de um treino. Envie um por vez" if tamanhos else "nenhum arquivo FIT"
        raise HTTPException(422, f"O arquivo .zip tem {quantos}")
    if tamanhos[0] > TAMANHO_MAXIMO:
        raise HTTPException(413, GRANDE)
    try:
        return fit.abrir_zip(conteudo)
    except fit.ArquivoInvalido:
        raise HTTPException(422, "O arquivo .zip não pôde ser aberto. Exporte de novo") from None


def ler_arquivo(conteudo: bytes) -> "Arquivo":
    from .garmin import fit

    conteudo = tirar_do_pacote(conteudo)
    # A assinatura fica nos bytes 8 a 11 de todo FIT.
    if conteudo[8:12] != b".FIT":
        raise HTTPException(422, NAO_E_FIT)
    try:
        return fit.ler(conteudo)
    except fit.ArquivoInvalido:
        raise HTTPException(422, INCOMPLETO) from None


def nome_do_perfil(valor: object, modalidade: str) -> str:
    """O nome do perfil do relógio, como "Trilha". O banco não aceita caracteres de controle."""
    texto = "".join(c for c in valor if c.isprintable()).strip() if isinstance(valor, str) else ""
    return texto[:NOME_MAXIMO] or NOMES[modalidade]


def linha(arquivo: "Arquivo") -> dict:
    """As colunas da atividade. Campo que o relógio não gravou fica vazio, nunca zero."""
    from .garmin import conversao, leitura

    if arquivo.tipo != "activity":
        # Sem nenhuma identificação, o arquivo foi cortado ou estragado logo no começo.
        raise HTTPException(422, "Este FIT não é de um treino feito" if arquivo.tipo else INCOMPLETO)
    s = arquivo.sessao
    if not s:
        raise HTTPException(422, "O arquivo não traz o resumo de um único treino. Exporte de novo")
    modalidade = MODALIDADES.get(s.get("sport"))
    if modalidade is None:
        raise HTTPException(422, "O painel acompanha só corrida e pedal")

    def numero(campo: str) -> int | float | None:
        valor = s.get(campo)
        return valor if isinstance(valor, int | float) and valor >= 0 else None

    inicio, duracao = s.get("start_time"), conversao.inteiro(numero("total_timer_time"))
    if not duracao:
        raise HTTPException(422, INCOMPLETO)
    if not isinstance(inicio, datetime) or inicio.year < PRIMEIRO_ANO:
        raise HTTPException(422, "A data do treino no arquivo não é válida")
    desvio = arquivo.desvio_utc_min
    if desvio is None:
        desvio = round(inicio.astimezone(config.fuso_horario).utcoffset().total_seconds() / 60)
    dia = datas.relogio_local(inicio, desvio).date()
    # Quem treina a leste pode já estar no dia seguinte.
    if dia > datas.hoje() + timedelta(days=1):
        raise HTTPException(422, "A data do treino no arquivo não é válida")
    return leitura.colunas_do_arquivo(modalidade, arquivo) | {
        "origem": ORIGEM,
        "id_origem": f"{modalidade}-{int(inicio.timestamp())}",
        "inicio": inicio,
        "desvio_utc_min": desvio,
        "data_local": dia,
        "modalidade": modalidade,
        "nome": nome_do_perfil(s.get("sport_profile_name"), modalidade),
        "distancia_m": conversao.inteiro(numero("total_distance")) or None,
        "duracao_s": duracao,
        "fc_media": conversao.inteiro(numero("avg_heart_rate")) or None,
        "carga": numero("training_load_peak"),
        "potencia_media": conversao.inteiro(numero("avg_power")),
        "arquivo_lido_em": datetime.now(UTC),
    }


def mesmo_treino(modalidade: str, inicio: datetime):
    perto = Atividade.inicio.between(inicio - MESMO_TREINO, inicio + MESMO_TREINO)
    return (Atividade.modalidade == modalidade) & perto


def assumir_enviadas(s: Session, linhas: list[dict]) -> None:
    """O treino que a pessoa enviou e agora veio do Garmin passa a ser o do Garmin, com o tipo escolhido."""
    enviadas = Atividade.origem == ORIGEM
    if not s.scalar(select(Atividade.id).where(enviadas).limit(1)):
        return
    for x in linhas:
        if x["inicio"] is None:
            continue
        do_garmin = (Atividade.origem == x["origem"]) & (Atividade.id_origem == x["id_origem"])
        ja_veio = s.scalar(select(Atividade.id).where(do_garmin))
        iguais = select(Atividade).where(enviadas, mesmo_treino(x["modalidade"], x["inicio"]))
        for a in s.scalars(iguais).all():
            if ja_veio:
                s.delete(a)
            else:
                a.origem, a.id_origem, ja_veio = x["origem"], x["id_origem"], a.id
                a.arquivo_lido_em = None
        s.flush()


rotas = APIRouter(prefix="/api/atividades", tags=["envio"])
BINARIO = {"schema": {"type": "string", "format": "binary"}}


@rotas.post(
    "/arquivo",
    status_code=201,
    openapi_extra={"requestBody": {"required": True, "content": {"application/octet-stream": BINARIO}}},
)
def enviar_arquivo(s: Sessao, conteudo: Annotated[bytes, Depends(corpo)]) -> Enviada:
    """Grava o treino de um arquivo .fit, ou do .zip exportado pelo Garmin Connect."""
    # As telas não carregam o leitor do Garmin. Só esta ação precisa dele.
    from .garmin import marcas

    arquivo = ler_arquivo(conteudo)
    nova = linha(arquivo)
    # Bloqueia a conta: dois envios do mesmo treino esperam um pelo outro, e nada entra se ela foi apagada.
    if s.scalar(select(Usuario.id).with_for_update()) is None:
        raise HTTPException(401, "Entre para continuar")
    tirar_ficticios(s)
    if s.scalar(select(Atividade.id).where(mesmo_treino(nova["modalidade"], nova["inicio"])).limit(1)):
        s.rollback()
        raise HTTPException(409, "Este treino já está no painel")
    gravar(s, Atividade, [nova])
    id_ = s.scalars(
        select(Atividade.id).where(Atividade.origem == ORIGEM, Atividade.id_origem == nova["id_origem"])
    ).one()
    for tabela, linhas in (
        (Volta, arquivo.voltas),
        (Marca, marcas.melhores(nova["modalidade"], arquivo)),
    ):
        gravar(s, tabela, [x | {"atividade_id": id_} for x in linhas])
    s.commit()
    registro.info("Um treino foi enviado por arquivo")
    return Enviada(id=id_)


@rotas.delete("/{id}", status_code=204)
def excluir_enviada(s: Sessao, id: Id) -> Response:
    """Só os treinos enviados. Os do Garmin voltariam na próxima sincronização."""
    a = s.get(Atividade, id)
    if a is None:
        raise HTTPException(404, "Atividade não encontrada")
    if a.origem != ORIGEM:
        raise HTTPException(409, "Só dá para excluir treinos enviados por arquivo")
    s.delete(a)
    s.commit()
    return Response(status_code=204)
