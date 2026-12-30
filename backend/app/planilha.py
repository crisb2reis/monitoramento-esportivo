"""A planilha de treino da pessoa: importar de um arquivo, montar à mão e ver o que foi cumprido."""

from collections.abc import Callable
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Body, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from . import arquivo_de_treinos, datas
from .banco import Sessao, conta_atual
from .esquemas import Modalidade
from .metas import Id, achar, recusar, texto_aceito
from .modelos import Atividade, Progresso, TreinoPlanejado
from .plano import recusa
from .rotas import MAIS_ANTIGA, ultima_data

MAXIMO_DE_SEMANAS = 52
MAIOR_OBSERVACAO = 1000
NOMES = {"corrida": "Corrida", "pedal": "Pedal"}


class DadosDoTreino(BaseModel):
    data: date
    modalidade: Modalidade
    # Vazio vira o nome da modalidade
    nome: str
    distancia_m: int | None = None
    duracao_s: int | None = None
    observacoes: str | None = None


class NovoTreino(DadosDoTreino):
    # O mesmo treino, no mesmo dia da semana, por quantas semanas
    semanas: int = 1


class Realizado(BaseModel):
    atividade_id: int
    distancia_m: int | None
    duracao_s: int


class TreinoNaPlanilha(DadosDoTreino):
    id: int
    # sem_dados: o dia passou, mas os dados dele ainda não chegaram do Garmin
    estado: Literal["planejado", "feito", "nao_feito", "sem_dados"]
    realizado: Realizado | None


class DiaDaPlanilha(BaseModel):
    data: date
    treinos: list[TreinoNaPlanilha]


class Planilha(BaseModel):
    hoje: date
    # Quantos treinos há na planilha inteira, e do primeiro ao último dia
    total: int
    primeiro_dia: date | None
    ultimo_dia: date | None
    # Da segunda ao domingo da semana pedida
    dias: list[DiaDaPlanilha]


class LinhaRecusada(BaseModel):
    # Vazia quando só uma aba foi lida
    aba: str
    linha: int
    motivo: str


class Leitura(BaseModel):
    treinos: list[DadosDoTreino]
    recusadas: list[LinhaRecusada]
    avisos: list[str]
    descansos: int


class Importacao(BaseModel):
    treinos: Annotated[
        list[DadosDoTreino], Field(min_length=1, max_length=arquivo_de_treinos.MAXIMO_DE_LINHAS)
    ]
    # Troca o que já estiver planejado do primeiro ao último dia do arquivo
    substituir: bool = False


class Importados(BaseModel):
    importados: int
    # Já estavam na planilha, iguais
    repetidos: int
    primeiro_dia: date
    ultimo_dia: date


rotas = APIRouter(prefix="/api/planilha", tags=["planilha"])


# Consulta


def realizadas(s: Session, de: date, ate: date) -> dict[tuple[date, str], list[Atividade]]:
    por_dia: dict[tuple[date, str], list[Atividade]] = {}
    consulta = select(Atividade).where(Atividade.data_local.between(de, ate)).order_by(*MAIS_ANTIGA)
    for a in s.scalars(consulta):
        por_dia.setdefault((a.data_local, a.modalidade), []).append(a)
    return por_dia


def atividades_chegaram(s: Session) -> Callable[[date], bool]:
    """Se a falta de atividade em um dia quer dizer que o treino não foi feito."""
    dados_ate = ultima_data(s)
    lidas = s.get(Progresso, (conta_atual(s), "atividades"))
    # Sem nenhuma sincronização, os dados são os fictícios, que chegam todos juntos.
    sincronizado = s.scalar(select(func.count()).select_from(Progresso)) > 0
    # Quem envia arquivos escolhe quais. O dia sem arquivo pode ter tido treino.
    enviados = s.scalar(select(func.count()).select_from(Atividade).where(Atividade.origem == "arquivo")) > 0

    def chegaram(dia: date) -> bool:
        # Um dado mais novo mostra que o relógio já enviou aquele dia. O próprio dia ainda pode estar no meio.
        if dados_ate is None or dia >= dados_ate:
            return False
        # O sono pode chegar antes das atividades, então elas têm a própria conta.
        return lidas.de <= dia < lidas.ate if lidas else not (sincronizado or enviados)

    return chegaram


@rotas.get("")
def planilha(
    s: Sessao,
    semana: Annotated[date | None, Query(ge=date(2000, 1, 1), le=date(2099, 12, 31))] = None,
) -> Planilha:
    """A semana que contém o dia pedido, ou a atual."""
    hoje = datas.hoje()
    pedido = semana or hoje
    inicio = pedido - timedelta(days=pedido.weekday())
    fim = inicio + timedelta(days=6)
    contas = select(func.count(), func.min(TreinoPlanejado.data), func.max(TreinoPlanejado.data))
    total, primeiro, ultimo = s.execute(contas).one()
    chegaram = atividades_chegaram(s)
    feitas = realizadas(s, inicio, fim)
    dias = {inicio + timedelta(days=i): [] for i in range(7)}
    consulta = select(TreinoPlanejado).where(TreinoPlanejado.data.between(inicio, fim))
    for t in s.scalars(consulta.order_by(TreinoPlanejado.data, TreinoPlanejado.id)):
        # Cada atividade cumpre um só treino, na ordem do dia.
        do_dia = feitas.get((t.data, t.modalidade))
        a = do_dia.pop(0) if do_dia else None
        if a:
            estado = "feito"
        elif t.data >= hoje:
            estado = "planejado"
        else:
            estado = "nao_feito" if chegaram(t.data) else "sem_dados"
        dias[t.data].append(
            TreinoNaPlanilha(
                id=t.id,
                data=t.data,
                modalidade=t.modalidade,
                nome=t.nome,
                distancia_m=t.distancia_m,
                duracao_s=t.duracao_s,
                observacoes=t.observacoes,
                estado=estado,
                realizado=a
                and Realizado(atividade_id=a.id, distancia_m=a.distancia_m, duracao_s=a.duracao_s),
            )
        )
    return Planilha(
        hoje=hoje,
        total=total,
        primeiro_dia=primeiro,
        ultimo_dia=ultimo,
        dias=[DiaDaPlanilha(data=d, treinos=t) for d, t in dias.items()],
    )


# Cadastro


def ajustar(s: Session, d: DadosDoTreino) -> dict[str, str]:
    """Limpa os textos e devolve o erro de cada campo."""
    hoje = datas.hoje()
    # Uma célula pode ter quebras de linha e tabulações.
    d.nome = " ".join(d.nome.split()) or NOMES[d.modalidade]
    d.observacoes = "\n".join(" ".join(p.split()) for p in (d.observacoes or "").splitlines()).strip() or None
    obs = d.observacoes
    erros = {}
    if motivo := recusa(s.info.get("esporte"), d.modalidade):
        erros["modalidade"] = motivo
    if not hoje - timedelta(days=366) <= d.data <= hoje + timedelta(days=2 * 366):
        erros["data"] = "A data precisa estar entre 1 ano atrás e 2 anos à frente"
    if not texto_aceito(d.nome) or len(d.nome) > 80:
        erros["nome"] = "Escreva um nome de até 80 letras"
    if d.distancia_m is not None and not 100 <= d.distancia_m <= 500_000:
        erros["distancia"] = "A distância precisa estar entre 0,1 e 500 km"
    if d.duracao_s is not None and not 60 <= d.duracao_s <= 86_400:
        erros["duracao"] = "A duração precisa estar entre 1 minuto e 24 horas"
    if obs and (len(obs) > MAIOR_OBSERVACAO or not texto_aceito(obs.replace("\n", " "))):
        erros["observacoes"] = f"Escreva até {MAIOR_OBSERVACAO} letras nas observações"
    return erros


@rotas.post("/treinos", status_code=204)
def criar(s: Sessao, dados: NovoTreino) -> None:
    erros = ajustar(s, dados)
    if not 1 <= dados.semanas <= MAXIMO_DE_SEMANAS:
        erros["semanas"] = f"Escolha de 1 a {MAXIMO_DE_SEMANAS} semanas"
    recusar(**erros)
    campos = dados.model_dump(exclude={"semanas", "data"})
    s.add_all(TreinoPlanejado(data=dados.data + timedelta(weeks=i), **campos) for i in range(dados.semanas))
    s.commit()


@rotas.put("/treinos/{id}", status_code=204)
def editar(s: Sessao, id: Id, dados: DadosDoTreino) -> None:
    treino = achar(s, TreinoPlanejado, id)
    recusar(**ajustar(s, dados))
    for campo, valor in dados.model_dump().items():
        setattr(treino, campo, valor)
    s.commit()


@rotas.delete("/treinos/{id}", status_code=204)
def excluir(s: Sessao, id: Id) -> None:
    s.delete(achar(s, TreinoPlanejado, id))
    s.commit()


@rotas.delete("", status_code=204)
def excluir_tudo(s: Sessao) -> None:
    """Só a planilha. As atividades ficam."""
    s.execute(delete(TreinoPlanejado))
    s.commit()


# Importação


@rotas.post("/leitura")
def ler_arquivo(
    s: Sessao, conteudo: Annotated[bytes, Body(media_type="application/octet-stream")] = b""
) -> Leitura:
    """Mostra o que seria importado. Não grava nada."""
    try:
        lido = arquivo_de_treinos.ler(conteudo, s.info.get("esporte"))
    except arquivo_de_treinos.ArquivoRecusado as erro:
        raise HTTPException(422, str(erro)) from None
    treinos, recusadas = [], []
    for aba, numero, campos, erros in lido.linhas:
        if not erros:
            treino = DadosDoTreino(**campos)
            erros = list(ajustar(s, treino).values())
        if erros:
            recusadas.append(LinhaRecusada(aba=aba, linha=numero, motivo=". ".join(erros)))
        else:
            treinos.append(treino)
    if not treinos and not recusadas:
        raise HTTPException(422, "A planilha não tem nenhum treino abaixo do cabeçalho")
    return Leitura(treinos=treinos, recusadas=recusadas, avisos=lido.avisos, descansos=lido.descansos)


def conteudo_do(t: DadosDoTreino | TreinoPlanejado) -> tuple:
    return tuple(getattr(t, campo) for campo in DadosDoTreino.model_fields)


@rotas.post("/importar")
def importar(s: Sessao, dados: Importacao) -> Importados:
    """Recebe os treinos já conferidos na prévia e confere de novo."""
    for t in dados.treinos:
        recusar(**ajustar(s, t))
    de, ate = min(t.data for t in dados.treinos), max(t.data for t in dados.treinos)
    periodo = TreinoPlanejado.data.between(de, ate)
    if dados.substituir:
        s.execute(delete(TreinoPlanejado).where(periodo))
    salvos = {conteudo_do(t) for t in s.scalars(select(TreinoPlanejado).where(periodo))}
    novos = [t for t in dados.treinos if conteudo_do(t) not in salvos]
    s.add_all(TreinoPlanejado(**t.model_dump()) for t in novos)
    s.commit()
    return Importados(
        importados=len(novos), repetidos=len(dados.treinos) - len(novos), primeiro_dia=de, ultimo_dia=ate
    )
