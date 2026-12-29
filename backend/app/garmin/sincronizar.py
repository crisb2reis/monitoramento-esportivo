"""Busca os dados no Garmin e grava no banco. Roda em um processo próprio, separado da API.

python -m app.garmin.sincronizar           fica rodando e sincroniza de tempos em tempos
python -m app.garmin.sincronizar --uma-vez sincroniza agora e termina
"""

import logging
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .. import datas
from ..banco import motor
from ..chave import chave_salva
from ..cofre import CofreFechado
from ..config import config
from ..gravacao import gravar
from ..modelos import (
    Atividade,
    ConexaoGarmin,
    Hrv,
    Importado,
    Mes,
    Noite,
    Progresso,
    ResumoDiario,
    Sincronizacao,
    Volta,
)
from ..sincronizacao import INTERROMPIDA, TRAVA
from . import conversao, leitura
from .cliente import DIAS_POR_PEDIDO, Garmin, abrir
from .erros import (
    ChaveRecusada,
    ConsultaRecusada,
    ErroDoGarmin,
    GarminIndisponivel,
    LimiteAtingido,
)
from .fit import ArquivoInvalido

registro = logging.getLogger(__name__)

# Dias consultados de novo a cada vez, para pegar envios atrasados e correções
RECONSULTAR = 7
HISTORICO = 365
# Depois de tantas consultas sem resposta, o Garmin está fora do ar e não adianta seguir.
DESISTIR_COM = 2
VERIFICAR_A_CADA_S = 5


class Desconectado(Exception):
    """A chave foi removida ou trocada no meio da sincronização."""

    def __init__(self) -> None:
        super().__init__("a chave do Garmin mudou durante a sincronização")


# Um leitor por tipo de dado. Cada um consulta o período e devolve quantos itens gravou, sem confirmar.
Leitor = Callable[[Session, Garmin, date, date], int]


def guardar(s: Session, tabela: type, linhas: list[dict]) -> int:
    """O primeiro dado real tira os fictícios, para os dois nunca se misturarem."""
    if linhas:
        for importada in Importado.__subclasses__():
            s.execute(delete(importada).where(importada.origem == "ficticio"))
        gravar(s, tabela, linhas)
    return len(linhas)


def sono(s: Session, g: Garmin, de: date, ate: date) -> int:
    return guardar(s, Noite, leitura.noites(g, de, ate))


def hrv(s: Session, g: Garmin, de: date, ate: date) -> int:
    return guardar(s, Hrv, leitura.hrv(g, de, ate))


def fc_repouso(s: Session, g: Garmin, de: date, ate: date) -> int:
    dias = leitura.fc_repouso(g, de, ate).items()
    linhas = [{"data": d, "origem": conversao.ORIGEM, "fc_repouso": fc} for d, fc in dias if fc is not None]
    return guardar(s, ResumoDiario, linhas)


def body_battery(s: Session, g: Garmin, de: date, ate: date) -> int:
    """Usa os horários de sono já gravados, então não depende da consulta de sono desta vez."""
    consulta = select(Noite.data, Noite.fim).where(
        Noite.data.between(de, ate), Noite.origem == conversao.ORIGEM
    )
    noites = [{"data": n.data, "fim": n.fim} for n in s.execute(consulta)]
    s.commit()
    niveis = leitura.body_battery(g, de, ate, noites)
    comum = {"origem": conversao.ORIGEM, "calculados": ["body_battery_ao_acordar"]}
    return guardar(
        s, ResumoDiario, [{"data": d, "body_battery_ao_acordar": n} | comum for d, n in niveis.items()]
    )


def vo2(s: Session, g: Garmin, de: date, ate: date) -> int:
    """Fica o último valor de cada mês. Por isso consulta meses inteiros."""
    fim_do_mes = (ate.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    valores = leitura.vo2(g, de.replace(day=1), min(fim_do_mes, datas.hoje()))
    meses: dict[date, dict] = {}
    for modalidade, dia, valor in sorted(valores, key=lambda x: x[1]):
        mes = dia.replace(day=1)
        vazio = {"mes": mes, "origem": conversao.ORIGEM, "vo2_corrida": None, "vo2_pedal": None}
        meses.setdefault(mes, vazio)[f"vo2_{modalidade}"] = valor
    return guardar(s, Mes, list(meses.values()))


def atividades(s: Session, g: Garmin, de: date, ate: date) -> int:
    linhas = leitura.atividades(g, de, ate)
    if not linhas:
        return 0
    do_garmin = Atividade.origem == conversao.ORIGEM
    ids = [x["id_origem"] for x in linhas]
    salvas = {
        a.id_origem: a for a in s.scalars(select(Atividade).where(do_garmin, Atividade.id_origem.in_(ids)))
    }
    for x in linhas:
        a = salvas.get(x["id_origem"])
        mesma = a is not None and (a.distancia_m, a.duracao_s) == (x["distancia_m"], x["duracao_s"])
        # Se a atividade foi corrigida no Garmin, o arquivo dela precisa ser lido de novo.
        x["arquivo_lido_em"] = a.arquivo_lido_em if mesma else None
        if x["zonas_s"] is None and mesma:
            x["zonas_s"] = a.zonas_s
    # Apagada no Garmin, sai daqui também. Os dias das pontas ficam de fora, porque podem vir incompletos.
    meio = Atividade.data_local.between(de + timedelta(days=1), ate - timedelta(days=1))
    s.execute(delete(Atividade).where(do_garmin, meio, Atividade.id_origem.not_in(ids)))
    return guardar(s, Atividade, linhas)


TIPOS: dict[str, tuple[str, Leitor]] = {
    "sono": ("Sono", sono),
    "hrv": ("HRV", hrv),
    "fc_repouso": ("FC de repouso", fc_repouso),
    "body_battery": ("Body Battery", body_battery),
    "vo2": ("VO2 máx.", vo2),
    "atividades": ("Atividades", atividades),
}


class Execucao:
    """Uma sincronização. Cada período é confirmado inteiro, junto com o progresso, ou não é gravado."""

    def __init__(self, s: Session, g: Garmin, cadastrada_em: datetime) -> None:
        self.s, self.g, self.cadastrada_em = s, g, cadastrada_em
        self.hoje = datas.hoje()
        self.itens = 0
        self.certos = 0
        self.falhas: dict[str, str] = {}
        self.sem_resposta = 0

    def confirmar(self, itens: int) -> None:
        """Grava só se a chave ainda for a mesma. Quem desconectou não recebe dados depois disso."""
        atual = self.s.scalar(
            select(ConexaoGarmin.cadastrada_em).where(ConexaoGarmin.id == 1).with_for_update(read=True)
        )
        if atual != self.cadastrada_em:
            self.s.rollback()
            raise Desconectado
        self.s.commit()
        self.itens += itens
        self.certos += 1

    @contextmanager
    def anotar_falha(self, nome: str) -> Iterator[None]:
        """Uma falha em um tipo não impede os outros. Chave recusada e limite de uso param tudo."""
        try:
            yield
        except (ChaveRecusada, LimiteAtingido, Desconectado):
            self.s.rollback()
            raise
        except GarminIndisponivel as erro:
            self.s.rollback()
            self.sem_resposta += 1
            if self.sem_resposta >= DESISTIR_COM:
                raise
            self.falhas[nome] = str(erro)
        except ErroDoGarmin as erro:
            self.s.rollback()
            self.falhas[nome] = str(erro)
        except SQLAlchemyError as erro:
            self.s.rollback()
            registro.error("%s: o banco recusou os dados (%s)", nome, type(erro).__name__)
            self.falhas[nome] = "o painel não conseguiu guardar os dados"

    def pular(self, tipo: str) -> bool:
        """O Body Battery usa os horários de sono. Sem eles, os dias seriam dados como vistos à toa."""
        return tipo == "body_battery" and "Sono" in self.falhas

    def buscar(self, tipo: str, de: date, ate: date) -> None:
        nome, ler = TIPOS[tipo]
        self.s.commit()  # Nenhuma transação fica aberta durante a espera pelo Garmin.
        itens = ler(self.s, self.g, de, ate)
        p = self.s.get(Progresso, tipo)
        if p is None:
            self.s.add(Progresso(tipo=tipo, de=de, ate=ate))
        else:
            p.de, p.ate = min(p.de, de), max(p.ate, ate)
        self.confirmar(itens)
        registro.info("%s: período de %d dias, %d itens", nome, (ate - de).days + 1, itens)

    def recentes(self) -> None:
        for tipo, (nome, _) in TIPOS.items():
            if self.pular(tipo):
                continue
            p = self.s.get(Progresso, tipo)
            # Depois de dias parado, volta até o último dia consultado.
            anterior = p.ate - timedelta(days=RECONSULTAR - 1) if p else None
            with self.anotar_falha(nome):
                self.buscar(tipo, anterior or self.hoje - timedelta(days=DIAS_POR_PEDIDO - 1), self.hoje)

    def historico(self) -> None:
        """Do mais novo para o mais antigo, alternando os tipos, para as telas se completarem juntas."""
        alvo = self.hoje - timedelta(days=HISTORICO)
        faltam = [t for t, (nome, _) in TIPOS.items() if nome not in self.falhas and not self.pular(t)]
        while faltam:
            for tipo in list(faltam):
                nome = TIPOS[tipo][0]
                if self.pular(tipo):
                    faltam.remove(tipo)
                    continue
                p = self.s.get(Progresso, tipo)
                if p.de <= alvo:
                    faltam.remove(tipo)
                    continue
                ate = p.de - timedelta(days=1)
                with self.anotar_falha(nome):
                    try:
                        self.buscar(tipo, max(alvo, ate - timedelta(days=DIAS_POR_PEDIDO - 1)), ate)
                    except ConsultaRecusada as erro:
                        if erro.codigo not in (400, 404):
                            raise
                        # Os dias recentes funcionaram, então o Garmin não oferece dados tão antigos.
                        self.s.rollback()
                        self.s.get(Progresso, tipo).de = alvo
                        self.confirmar(0)
                if nome in self.falhas:
                    faltam.remove(tipo)

    def arquivos(self) -> None:
        """Voltas, zonas e ritmo de cada atividade nova, um arquivo por vez, da mais recente para trás."""
        pendentes = self.s.scalars(
            select(Atividade.id)
            .where(Atividade.origem == conversao.ORIGEM, Atividade.arquivo_lido_em.is_(None))
            .order_by(Atividade.data_local.desc(), Atividade.id.desc())
        ).all()
        recusadas = 0
        for id_ in pendentes:
            with self.anotar_falha("Detalhes das atividades"):
                try:
                    self.arquivo(id_)
                except ConsultaRecusada as erro:
                    recusadas += 1
                    self.falhas["Detalhes das atividades"] = str(erro)
                    if recusadas >= 3:
                        raise
            if recusadas >= 3:
                return

    def arquivo(self, id_: int) -> None:
        a = self.s.get(Atividade, id_)
        lida = {"id_origem": a.id_origem, "modalidade": a.modalidade, "zonas_s": a.zonas_s}
        self.s.commit()
        colunas, voltas = {"trecho_m": None, "trechos": None}, []
        try:
            colunas, voltas = leitura.detalhes(self.g, lida)
        except ArquivoInvalido as erro:
            registro.warning("Uma atividade ficou sem detalhes: %s", erro)
        except ConsultaRecusada as erro:
            # Atividade digitada à mão não tem arquivo.
            if erro.codigo != 404:
                raise
        mudou = self.s.execute(
            update(Atividade)
            .where(Atividade.id == id_)
            .values(**colunas, arquivo_lido_em=datetime.now(UTC))
            .returning(Atividade.id)
        ).all()
        if mudou:
            self.s.execute(delete(Volta).where(Volta.atividade_id == id_))
            gravar(self.s, Volta, [v | {"atividade_id": id_} for v in voltas])
        self.confirmar(len(mudou))

    def tudo(self) -> None:
        self.recentes()
        self.arquivos()
        self.historico()
        self.arquivos()


def sincronizar(s: Session, chave: str) -> str:
    """Roda uma sincronização, registra e devolve o resultado."""
    conexao = s.get(ConexaoGarmin, 1, populate_existing=True)
    if conexao is None:
        return "falha"
    cadastrada_em, conexao.pedida_em = conexao.cadastrada_em, None
    atual = Sincronizacao(iniciada_em=datetime.now(UTC))
    s.add(atual)
    s.commit()
    id_, execucao, parou = atual.id, None, None
    registro.info("Sincronização %d começou", id_)
    try:
        with abrir(s, chave) as g:
            execucao = Execucao(s, g, cadastrada_em)
            execucao.tudo()
    except (ErroDoGarmin, Desconectado) as erro:
        parou = str(erro)
    except Exception as erro:
        # O texto de um erro inesperado poderia trazer dados. Fica só o tipo.
        parou = "o painel teve um erro inesperado"
        registro.error("Sincronização %d: erro inesperado (%s)", id_, type(erro).__name__)
    s.rollback()
    falhas = [f"{nome}: {motivo}" for nome, motivo in execucao.falhas.items()] if execucao else []
    if parou:
        falhas.append(parou)
    certos, itens = (execucao.certos, execucao.itens) if execucao else (0, 0)
    resultado = "sucesso" if not falhas else "parcial" if certos else "falha"
    s.execute(
        update(Sincronizacao)
        .where(Sincronizacao.id == id_)
        .values(
            terminada_em=datetime.now(UTC),
            resultado=resultado,
            itens=itens,
            mensagem="; ".join(falhas) or None,
        )
    )
    s.commit()
    registro.info("Sincronização %d terminou: %s, %d itens", id_, resultado, itens)
    return resultado


def esta_na_hora(s: Session) -> bool:
    """Só vale para quem está com a trava: uma sincronização aberta aqui é uma que caiu no meio."""
    c = s.get(ConexaoGarmin, 1, populate_existing=True)
    if c is None:
        return False
    if c.pedida_em:
        return True
    if c.recusada_em:
        return False
    ultima = s.scalar(select(Sincronizacao).order_by(Sincronizacao.iniciada_em.desc()).limit(1))
    if ultima is None or ultima.terminada_em is None or ultima.iniciada_em < c.cadastrada_em:
        return True
    return datetime.now(UTC) - ultima.iniciada_em >= timedelta(minutes=config.sincronizar_a_cada_min)


@contextmanager
def com_a_trava() -> Iterator[bool]:
    """Falso quando outro processo já está sincronizando. Se este cair, o banco solta a trava."""
    with motor.connect().execution_options(isolation_level="AUTOCOMMIT") as conexao:
        minha = bool(conexao.scalar(select(func.pg_try_advisory_lock(TRAVA))))
        try:
            yield minha
        finally:
            if minha:
                conexao.execute(select(func.pg_advisory_unlock(TRAVA)))


def verificar(s: Session, agora: bool = False) -> str | None:
    """Sincroniza se for a hora. Devolve o resultado, ou None quando não havia o que fazer."""
    if not (agora or esta_na_hora(s)):
        return None
    with com_a_trava() as minha:
        # Outro processo pode ter terminado entre a primeira conferência e a trava.
        if not minha or not (agora or esta_na_hora(s)):
            return None
        chave = chave_salva(s)
        if chave is None:
            return None
        s.execute(
            update(Sincronizacao)
            .where(Sincronizacao.terminada_em.is_(None))
            .values(terminada_em=datetime.now(UTC), resultado="falha", mensagem=INTERROMPIDA)
        )
        return sincronizar(s, chave)


def principal() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
    # O nível INFO fica só para este módulo: o cliente oficial registraria os endereços consultados.
    registro.setLevel(logging.INFO)
    if "--uma-vez" in sys.argv[1:]:
        with Session(motor) as s:
            resultado = verificar(s, agora=True)
        print(f"Resultado: {resultado or 'nada a fazer'}")
        return 0 if resultado in ("sucesso", None) else 1
    registro.info("Sincronização ligada, a cada %d minutos", config.sincronizar_a_cada_min)
    avisou = False
    while True:
        try:
            with Session(motor) as s:
                verificar(s)
            avisou = False
        except (CofreFechado, SQLAlchemyError) as erro:
            # Banco reiniciando ou chave de cifragem trocada: avisa uma vez e continua tentando.
            if not avisou:
                registro.warning("A sincronização está parada (%s)", type(erro).__name__)
            avisou = True
        time.sleep(VERIFICAR_A_CADA_S)


if __name__ == "__main__":
    sys.exit(principal())
