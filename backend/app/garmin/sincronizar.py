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

from .. import datas, registros
from ..banco import conta_atual, identificar, motor
from ..chave import chave_salva, conexao
from ..cofre import CofreFechado
from ..config import config
from ..envio import assumir_enviadas
from ..gravacao import gravar, tirar_ficticios, travar_atividades
from ..modelos import (
    Atividade,
    ConexaoGarmin,
    Hrv,
    Marca,
    Mes,
    Noite,
    Progresso,
    ResumoDiario,
    Sincronizacao,
    Usuario,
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

# Com "python -m", __name__ vira "__main__".
registro = logging.getLogger("app.garmin.sincronizar")

# Dias consultados de novo a cada vez, para pegar envios atrasados e correções
RECONSULTAR = 7
HISTORICO = 365
# Depois de tantas consultas sem resposta, o Garmin está fora do ar e não adianta seguir.
DESISTIR_COM = 2
# Um arquivo que o Garmin recusou depois de tantas falhas não é mais pedido.
TENTATIVAS_POR_ARQUIVO = 5
# Depois de tantas sincronizações seguidas com recusa, os dias mais antigos não existem no Garmin.
RECUSAS_DO_HISTORICO = 3
VERIFICAR_A_CADA_S = 5
# Se uma destas mudar no Garmin, o arquivo é lido de novo. A cadência e os trechos dependem do esporte.
DEFINEM_O_ARQUIVO = ("modalidade", "distancia_m", "duracao_s")
# Um arquivo que não dá para ler deixa estas vazias.
COLUNAS_DO_ARQUIVO = ("trecho_m", "trechos", "percurso", "metricas", "serie", "deriva_pct")
NAO_GUARDOU = "o painel não conseguiu guardar os dados"


class Desconectado(Exception):
    """A chave foi removida ou trocada, ou a conta foi suspensa, no meio da sincronização."""

    def __init__(self) -> None:
        super().__init__("a chave do Garmin ou o acesso da conta mudou durante a sincronização")


# Cada tipo de dado consulta o período e devolve a função que grava e conta os itens. Assim, a espera
# pelo Garmin fica fora da transação, e a conferência da chave vem antes da primeira gravação.
Gravador = Callable[[], int]
Leitor = Callable[[Session, Garmin, date, date], Gravador]


def guardar(s: Session, tabela: type, linhas: list[dict]) -> int:
    if linhas:
        tirar_ficticios(s)
        gravar(s, tabela, linhas)
    return len(linhas)


def sono(s: Session, g: Garmin, de: date, ate: date) -> Gravador:
    linhas = leitura.noites(g, de, ate)
    return lambda: guardar(s, Noite, linhas)


def hrv(s: Session, g: Garmin, de: date, ate: date) -> Gravador:
    linhas = leitura.hrv(g, de, ate)
    return lambda: guardar(s, Hrv, linhas)


def fc_repouso(s: Session, g: Garmin, de: date, ate: date) -> Gravador:
    dias = leitura.fc_repouso(g, de, ate).items()
    linhas = [{"data": d, "origem": conversao.ORIGEM, "fc_repouso": fc} for d, fc in dias if fc is not None]
    return lambda: guardar(s, ResumoDiario, linhas)


def body_battery(s: Session, g: Garmin, de: date, ate: date) -> Gravador:
    """Usa os horários de sono já gravados, então não depende da consulta de sono desta vez."""
    reais = Noite.origem == conversao.ORIGEM
    consulta = select(Noite.data, Noite.fim).where(Noite.data.between(de, ate), reais)
    noites = [{"data": n.data, "fim": n.fim} for n in s.execute(consulta)]
    s.commit()
    niveis = leitura.body_battery(g, de, ate, noites)
    comum = {"origem": conversao.ORIGEM, "calculados": ["body_battery_ao_acordar"]}
    linhas = [{"data": d, "body_battery_ao_acordar": n} | comum for d, n in niveis.items()]
    return lambda: guardar(s, ResumoDiario, linhas)


def vo2(s: Session, g: Garmin, de: date, ate: date) -> Gravador:
    """Fica o último valor de cada mês. Por isso consulta meses inteiros."""
    fim_do_mes = (ate.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    valores = leitura.vo2(g, de.replace(day=1), min(fim_do_mes, datas.hoje()))
    meses: dict[date, dict] = {}
    for modalidade, dia, valor in sorted(valores, key=lambda x: x[1]):
        mes = dia.replace(day=1)
        vazio = {"mes": mes, "origem": conversao.ORIGEM, "vo2_corrida": None, "vo2_pedal": None}
        meses.setdefault(mes, vazio)[f"vo2_{modalidade}"] = valor
    return lambda: guardar(s, Mes, list(meses.values()))


def atividades(s: Session, g: Garmin, de: date, ate: date) -> Gravador:
    pulados = g.pulados
    linhas = leitura.atividades(g, de, ate)
    completa = g.pulados == pulados

    def gravar_atividades() -> int:
        if not linhas:
            return 0
        # Um envio ou uma exclusão pela tela espera esta gravação terminar.
        travar_atividades(s)
        do_garmin = Atividade.origem == conversao.ORIGEM
        ids = [x["id_origem"] for x in linhas]
        assumir_enviadas(s, linhas)
        ja_salvas = s.scalars(select(Atividade).where(do_garmin, Atividade.id_origem.in_(ids)))
        salvas = {a.id_origem: a for a in ja_salvas}
        for x in linhas:
            a = salvas.get(x["id_origem"])
            mesma = a is not None and all(getattr(a, c) == x[c] for c in DEFINEM_O_ARQUIVO)
            # Se a atividade foi corrigida no Garmin, o arquivo dela precisa ser lido de novo.
            x["arquivo_lido_em"] = a.arquivo_lido_em if mesma else None
            x["arquivo_tentativas"] = a.arquivo_tentativas if mesma else 0
            if x["zonas_s"] is None and mesma:
                x["zonas_s"] = a.zonas_s
        if completa:
            # Apagada no Garmin, sai daqui também. Os dias das pontas podem vir incompletos e ficam de fora.
            meio = Atividade.data_local.between(de + timedelta(days=1), ate - timedelta(days=1))
            s.execute(delete(Atividade).where(do_garmin, meio, Atividade.id_origem.not_in(ids)))
        return guardar(s, Atividade, linhas)

    return gravar_atividades


TIPOS: dict[str, tuple[str, Leitor]] = {
    "sono": ("Sono", sono),
    "hrv": ("HRV", hrv),
    "fc_repouso": ("FC de repouso", fc_repouso),
    "body_battery": ("Body Battery", body_battery),
    "vo2": ("VO2 máx.", vo2),
    "atividades": ("Atividades", atividades),
}
# Nem toda conta tem. Uma recusa quer dizer que o dado não existe, e não que algo falhou.
OPCIONAIS = {"vo2"}
NAO_EXISTE = (400, 403, 404)


def suspensa(s: Session) -> bool:
    consulta = select(Usuario.suspensa_em).where(Usuario.id == conta_atual(s))
    return s.scalar(consulta) is not None


class Execucao:
    """Uma sincronização. Cada período é gravado inteiro, junto com o progresso, ou não é gravado."""

    def __init__(self, s: Session, g: Garmin, cadastrada_em: datetime) -> None:
        self.s, self.g, self.cadastrada_em = s, g, cadastrada_em
        self.hoje = datas.hoje()
        self.itens = 0
        self.certos = 0
        self.falhas: dict[str, str] = {}
        # Problemas que não param o tipo de dado
        self.avisos: dict[str, str] = {}
        self.sem_resposta = 0

    def progresso(self, tipo: str) -> Progresso | None:
        return self.s.get(Progresso, (conta_atual(self.s), tipo))

    def conferir_chave(self) -> None:
        """Abre cada gravação. Quem desconectou, trocou a chave ou foi suspenso não recebe mais dados."""
        atual = self.s.scalar(select(ConexaoGarmin.cadastrada_em).with_for_update(read=True))
        if atual != self.cadastrada_em or suspensa(self.s):
            raise Desconectado

    def confirmar(self, itens: int) -> None:
        self.s.commit()
        self.itens += itens
        self.certos += 1

    @contextmanager
    def anotar_falha(self, nome: str) -> Iterator[None]:
        """Uma falha em um tipo não impede os outros. Chave recusada e limite de uso param tudo."""
        try:
            yield
            self.sem_resposta = 0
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
            self.falhas[nome] = NAO_GUARDOU

    def pular(self, tipo: str) -> bool:
        """O Body Battery usa os horários de sono. Sem eles, os dias seriam dados como vistos à toa."""
        return tipo == "body_battery" and "Sono" in self.falhas

    def buscar(self, tipo: str, de: date, ate: date) -> None:
        nome, ler = TIPOS[tipo]
        self.s.commit()  # Nenhuma transação fica aberta durante a espera pelo Garmin.
        pulados = self.g.pulados
        gravador = ler(self.s, self.g, de, ate)
        self.conferir_chave()
        itens = gravador()
        p = self.progresso(tipo)
        if p is None:
            self.s.add(Progresso(tipo=tipo, de=de, ate=ate))
        else:
            if de < p.de:
                p.recusas = 0
            p.de, p.ate = min(p.de, de), max(p.ate, ate)
        self.confirmar(itens)
        if self.g.pulados > pulados:
            self.avisos[nome] = "alguns registros vieram em um formato que o painel não conhece"
        registro.info("%s: período de %d dias, %d itens", nome, (ate - de).days + 1, itens)

    def recentes(self) -> None:
        for tipo, (nome, _) in TIPOS.items():
            if self.pular(tipo):
                continue
            p = self.progresso(tipo)
            # Depois de dias parado, volta até o último dia consultado.
            anterior = p.ate - timedelta(days=RECONSULTAR - 1) if p else None
            with self.anotar_falha(nome):
                try:
                    self.buscar(tipo, anterior or self.hoje - timedelta(days=DIAS_POR_PEDIDO - 1), self.hoje)
                except ConsultaRecusada as erro:
                    if tipo not in OPCIONAIS or erro.codigo not in NAO_EXISTE:
                        raise
                    self.s.rollback()
                    registro.info("%s: o Garmin não oferece este dado (código %d)", nome, erro.codigo)

    def historico(self) -> None:
        """Do mais novo para o mais antigo, alternando os tipos, para as telas se completarem juntas."""
        alvo = self.hoje - timedelta(days=HISTORICO)
        faltam = [t for t, (nome, _) in TIPOS.items() if nome not in self.falhas]
        while faltam:
            for tipo in list(faltam):
                nome = TIPOS[tipo][0]
                p = self.progresso(tipo)
                if self.pular(tipo) or p is None or p.de <= alvo or p.recusas >= RECUSAS_DO_HISTORICO:
                    faltam.remove(tipo)
                    continue
                with self.anotar_falha(nome):
                    if not self.buscar_antes(tipo, p.de, alvo):
                        faltam.remove(tipo)
                if nome in self.falhas and tipo in faltam:
                    faltam.remove(tipo)

    def buscar_antes(self, tipo: str, dia: date, alvo: date) -> bool:
        """Falso quando o Garmin não aceita dias tão antigos. Tenta também uma semana, porque o limite
        pode cair no meio do período."""
        ate = dia - timedelta(days=1)
        for tamanho in (DIAS_POR_PEDIDO, 7):
            try:
                self.buscar(tipo, max(alvo, ate - timedelta(days=tamanho - 1)), ate)
                return True
            except ConsultaRecusada as erro:
                self.s.rollback()
                if erro.codigo not in NAO_EXISTE:
                    raise
        p = self.progresso(tipo)
        p.recusas += 1
        if p.recusas < RECUSAS_DO_HISTORICO:
            self.avisos[TIPOS[tipo][0]] = (
                "o Garmin recusou os dias mais antigos, e o painel vai tentar de novo"
            )
        self.s.commit()
        return False

    def arquivos(self) -> None:
        """Voltas, zonas, ritmo, percurso e medidas de cada atividade nova, da mais recente para trás."""
        nome = "Detalhes das atividades"
        pendentes = self.s.scalars(
            select(Atividade.id)
            .where(Atividade.origem == conversao.ORIGEM, Atividade.arquivo_lido_em.is_(None))
            .order_by(Atividade.arquivo_tentativas, Atividade.data_local.desc(), Atividade.id.desc())
        ).all()
        seguidas = 0
        for id_ in pendentes:
            try:
                self.arquivo(id_)
                seguidas = 0
            except (ChaveRecusada, LimiteAtingido):
                raise
            except (ErroDoGarmin, SQLAlchemyError) as erro:
                self.s.rollback()
                self.avisos[nome] = str(erro) if isinstance(erro, ErroDoGarmin) else NAO_GUARDOU
                self.contar_tentativa(id_, desistir=isinstance(erro, ConsultaRecusada))
                seguidas += 1
                if seguidas >= 3:
                    return

    def contar_tentativa(self, id_: int, desistir: bool) -> None:
        """Quem falha vai para o fim da fila. Só se desiste de um arquivo recusado: queda do Garmin passa."""
        a = self.s.get(Atividade, id_)
        if a is not None:
            a.arquivo_tentativas += 1
            if desistir and a.arquivo_tentativas >= TENTATIVAS_POR_ARQUIVO:
                a.arquivo_lido_em = datetime.now(UTC)
        self.s.commit()

    def arquivo(self, id_: int) -> None:
        a = self.s.get(Atividade, id_)
        if a is None:
            self.conferir_chave()
            return
        lida = {"id_origem": a.id_origem, "modalidade": a.modalidade, "zonas_s": a.zonas_s}
        self.s.commit()
        colunas, voltas, marcas = dict.fromkeys(COLUNAS_DO_ARQUIVO), [], []
        try:
            colunas, voltas, marcas = leitura.detalhes(self.g, lida)
        except ArquivoInvalido as erro:
            registro.warning("Uma atividade ficou sem detalhes: %s", erro)
        except ConsultaRecusada as erro:
            # Atividade digitada à mão não tem arquivo: vem 404 ou uma resposta vazia, sem código.
            if erro.codigo not in (None, 404):
                raise
            # Se ela já teve um, o que foi lido antes continua valendo.
            colunas, voltas, marcas = {}, None, None
        self.conferir_chave()
        mudou = self.s.execute(
            update(Atividade)
            .where(Atividade.id == id_)
            .values(**colunas, arquivo_lido_em=datetime.now(UTC))
            .returning(Atividade.id)
        ).all()
        if mudou:
            for tabela, linhas in ((Volta, voltas), (Marca, marcas)):
                if linhas is None:
                    continue
                self.s.execute(delete(tabela).where(tabela.atividade_id == id_))
                gravar(self.s, tabela, [x | {"atividade_id": id_} for x in linhas])
        self.confirmar(len(mudou))

    def tudo(self) -> None:
        self.recentes()
        self.historico()
        self.arquivos()


def sincronizar(s: Session, chave: str) -> str:
    """Roda uma sincronização, registra e devolve o resultado."""
    c = conexao(s, populate_existing=True)
    if c is None:
        return "falha"
    cadastrada_em, c.pedida_em = c.cadastrada_em, None
    atual = Sincronizacao(iniciada_em=datetime.now(UTC))
    s.add(atual)
    s.flush()
    id_, execucao, parou = atual.id, None, None
    s.commit()
    registros.execucao.set(id_)
    registro.info("Sincronização começou")
    try:
        with abrir(s, chave) as g:
            execucao = Execucao(s, g, cadastrada_em)
            execucao.tudo()
    except (ErroDoGarmin, Desconectado) as erro:
        parou = str(erro)
    except Exception as erro:
        # O texto de um erro inesperado poderia trazer dados. Fica só o tipo.
        parou = "o painel teve um erro inesperado"
        registro.error("Erro inesperado (%s)", type(erro).__name__)
    s.rollback()
    problemas = execucao.avisos | execucao.falhas if execucao else {}
    falhas = [f"{nome}: {motivo}" for nome, motivo in problemas.items()]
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
    registro.info("Sincronização terminou: %s, %d itens", resultado, itens)
    registros.execucao.set(None)
    return resultado


def esta_na_hora(s: Session) -> bool:
    """Só vale para quem está com a trava: uma sincronização aberta aqui é uma que caiu no meio."""
    c = conexao(s, populate_existing=True)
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
def com_a_trava(conta: int) -> Iterator[bool]:
    """Falso quando outro processo já está sincronizando esta conta. Se este cair, o banco solta a trava."""
    with motor.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        minha = bool(c.scalar(select(func.pg_try_advisory_lock(TRAVA, conta))))
        try:
            yield minha
        finally:
            if minha:
                c.execute(select(func.pg_advisory_unlock(TRAVA, conta)))


def verificar(s: Session, agora: bool = False) -> str | None:
    """Sincroniza a conta identificada, se for a hora. None: não havia o que fazer."""
    if not (agora or esta_na_hora(s)):
        return None
    with com_a_trava(conta_atual(s)) as minha:
        # Entre a primeira conferência e a trava, outro processo pode ter terminado, ou a conta sido suspensa.
        if not minha or suspensa(s) or not (agora or esta_na_hora(s)):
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


def contas() -> list[int]:
    """As contas sem suspensão, com ou sem chave. Saber quem tem uma já exige identificar a conta."""
    with Session(motor) as s:
        return list(s.scalars(select(Usuario.id).where(Usuario.suspensa_em.is_(None)).order_by(Usuario.id)))


def verificar_todas(avisadas: set[int], agora: bool = False) -> list[str | None]:
    """Uma conta por vez, cada uma com a própria sessão. O problema de uma não impede as outras."""
    resultados = []
    for conta in contas():
        try:
            with Session(motor) as s:
                identificar(s, conta)
                resultados.append(verificar(s, agora))
            avisadas.discard(conta)
        except (CofreFechado, SQLAlchemyError) as erro:
            # Banco reiniciando ou chave de cifragem trocada: avisa uma vez e continua tentando.
            if conta not in avisadas:
                registro.warning("A sincronização da conta %d está parada (%s)", conta, type(erro).__name__)
            avisadas.add(conta)
            resultados.append("falha")
    return resultados


def principal() -> int:
    registros.configurar()
    if "--uma-vez" in sys.argv[1:]:
        resultados = verificar_todas(set(), agora=True)
        print(f"Resultado: {', '.join(r or 'nada a fazer' for r in resultados) or 'nada a fazer'}")
        return 0 if set(resultados) <= {"sucesso", None} else 1
    registro.info("Sincronização ligada, a cada %d minutos", config.sincronizar_a_cada_min)
    avisadas: set[int] = set()
    sem_banco = False
    while True:
        try:
            verificar_todas(avisadas)
            sem_banco = False
        except SQLAlchemyError as erro:
            if not sem_banco:
                registro.warning("A sincronização está parada (%s)", type(erro).__name__)
            sem_banco = True
        time.sleep(VERIFICAR_A_CADA_S)


if __name__ == "__main__":
    sys.exit(principal())
