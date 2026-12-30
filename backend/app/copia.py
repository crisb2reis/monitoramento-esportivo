"""Backup diário e cifrado do banco.

python -m app.copia                      fica rodando e faz uma cópia por dia
python -m app.copia agora                faz uma cópia e termina
python -m app.copia restaurar ARQUIVO    recupera uma cópia em um banco sem dados da pessoa
"""

import json
import logging
import re
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import psycopg
from alembic import command
from alembic.config import Config as ConfigAlembic
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.util import CommandError
from psycopg import sql
from sqlalchemy import Connection, inspect, select, text
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from . import registros
from .banco import motor
from .cofre import CofreFechado, cifrar_bytes, decifrar_bytes
from .config import config
from .datas import dia_local, hoje
from .modelos import Assinatura, Base, Importado, SessaoDeAcesso, TentativaDeEntrada, Usuario

registro = logging.getLogger("app.copia")

FORMATO = 1
# Só as diárias entram no rodízio. As feitas com "agora" levam também a hora e nunca são apagadas.
DIARIA = re.compile(r"painel-(\d{4}-\d{2}-\d{2})\.copia")
VERIFICAR_A_CADA_S = 600
# Só valem para o painel de agora. Depois de restaurar, basta entrar de novo.
FORA = {SessaoDeAcesso.__tablename__, TentativaDeEntrada.__tablename__}


class ErroNaCopia(Exception):
    """A mensagem não traz nada do conteúdo."""


@contextmanager
def _sem_valores() -> Iterator[None]:
    """O COPY usa o psycopg direto, e o erro dele repete a linha recusada. Fica só o tipo."""
    try:
        yield
    except psycopg.Error as erro:
        raise ErroNaCopia(f"O banco recusou a operação ({type(erro).__name__})") from None


def _alembic() -> ConfigAlembic:
    return ConfigAlembic(str(Path(__file__).parents[1] / "alembic.ini"))


def _tabelas() -> list[str]:
    """Todas as tabelas, com as que são referidas por outras primeiro."""
    return [t.name for t in Base.metadata.sorted_tables if t.name not in FORA]


def montar() -> bytes:
    """O conteúdo de todas as tabelas em um mesmo instante, cifrado."""
    pacote = BytesIO()
    with motor.connect().execution_options(isolation_level="REPEATABLE READ") as c:
        revisao = MigrationContext.configure(c).get_current_revision()
        if revisao != ScriptDirectory.from_config(_alembic()).get_current_head():
            raise ErroNaCopia("O banco não está na versão deste código. Rode as migrações antes")
        cursor = c.connection.driver_connection.cursor()
        tabelas = []
        with ZipFile(pacote, "w", ZIP_DEFLATED) as z:
            for nome in _tabelas():
                colunas = [coluna.name for coluna in Base.metadata.tables[nome].columns]
                with _sem_valores(), z.open(nome, "w", force_zip64=True) as destino:
                    with cursor.copy(_copy(nome, colunas, "TO STDOUT")) as origem:
                        for pedaco in origem:
                            destino.write(pedaco)
                tabelas.append({"nome": nome, "colunas": colunas, "linhas": cursor.rowcount})
            manifesto = {
                "formato": FORMATO,
                "feita_em": datetime.now(UTC).isoformat(),
                "revisao": revisao,
                "tabelas": tabelas,
            }
            z.writestr("manifesto.json", json.dumps(manifesto))
    return cifrar_bytes(pacote.getvalue())


def _copy(tabela: str, colunas: list[str], direcao: str) -> sql.Composed:
    nomes = sql.SQL(", ").join(map(sql.Identifier, colunas))
    return sql.SQL("COPY {} ({}) " + direcao).format(sql.Identifier(tabela), nomes)


def fazer(pasta: Path, nome: str) -> Path:
    conteudo = montar()
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / nome
    # Com o nome final só no fim, uma queda no meio não deixa um arquivo cortado parecendo bom.
    parcial = destino.with_suffix(".parcial")
    parcial.write_bytes(conteudo)
    parcial.replace(destino)
    registro.info("Cópia %s pronta, com %d KB", nome, len(conteudo) // 1024)
    return destino


def nome_diario(dia: date) -> str:
    return f"painel-{dia}.copia"


def fazer_agora(pasta: Path) -> Path:
    """Não troca a cópia do dia: quem apagou algo por engano ainda tem a que foi feita antes."""
    return fazer(pasta, f"painel-{datetime.now(config.fuso_horario):%Y-%m-%d-%H%M%S}.copia")


def fazer_a_do_dia(pasta: Path) -> Path:
    nova = fazer(pasta, nome_diario(hoje()))
    diarias = sorted(p for p in pasta.iterdir() if DIARIA.fullmatch(p.name) and p != nova)
    # A nova conta como uma das guardadas.
    for antiga in diarias[: max(0, len(diarias) + 1 - config.guardar_copias)]:
        antiga.unlink()
    return nova


def abrir(arquivo: Path) -> tuple[dict, dict[str, bytes]]:
    """Confere tudo antes de tocar no banco."""
    try:
        conteudo = decifrar_bytes(arquivo.read_bytes())
    except OSError:
        raise ErroNaCopia("Não deu para ler o arquivo") from None
    except CofreFechado:
        raise ErroNaCopia(
            "Não deu para abrir a cópia. Ela está danificada ou foi feita com outra CHAVE_DE_CIFRAGEM"
        ) from None
    with ZipFile(BytesIO(conteudo)) as z:
        manifesto = json.loads(z.read("manifesto.json"))
        if manifesto["formato"] != FORMATO:
            raise ErroNaCopia("A cópia foi feita por uma versão mais nova do painel. Atualize o código")
        dados = {t["nome"]: z.read(t["nome"]) for t in manifesto["tabelas"]}
    conhecidas = {r.revision for r in ScriptDirectory.from_config(_alembic()).walk_revisions()}
    if manifesto["revisao"] not in conhecidas:
        raise ErroNaCopia("A cópia foi feita por uma versão mais nova do painel. Atualize o código")
    return manifesto, dados


def tem_dados_da_pessoa(c: Connection, contar_a_conta: bool = True) -> bool:
    """Um painel recém-instalado tem só dados fictícios, que podem ser trocados."""
    existentes = set(inspect(c).get_table_names())
    ficticias = {t.__tablename__ for t in Importado.__subclasses__()}
    for nome in existentes & set(_tabelas()):
        if nome == Usuario.__tablename__ and not contar_a_conta:
            continue
        tabela = Base.metadata.tables[nome]
        consulta = select(text("1")).select_from(tabela).limit(1)
        if nome in ficticias:
            consulta = consulta.where(tabela.c.origem != "ficticio")
        elif nome == Assinatura.__tablename__ and not contar_a_conta:
            # O teste grátis nasce junto com a conta.
            consulta = consulta.where(tabela.c.plano != "teste")
        elif nome in ("voltas", "melhores_marcas"):
            continue  # Pertencem às atividades, já conferidas.
        if c.execute(consulta).first():
            return True
    return False


def restaurar(arquivo: Path) -> dict:
    """Recria as tabelas na versão da cópia, carrega tudo de uma vez e atualiza para a versão do código."""
    manifesto, dados = abrir(arquivo)
    with motor.connect() as c:
        if tem_dados_da_pessoa(c):
            raise ErroNaCopia("Este banco já tem uma conta ou dados seus. Restaure em um banco novo")
    alembic = _alembic()
    command.downgrade(alembic, "base")
    command.upgrade(alembic, manifesto["revisao"])
    with motor.begin() as c:
        cursor = c.connection.driver_connection.cursor()
        for t in manifesto["tabelas"]:
            with _sem_valores(), cursor.copy(_copy(t["nome"], t["colunas"], "FROM STDIN")) as destino:
                destino.write(dados[t["nome"]])
            if cursor.rowcount != t["linhas"]:
                raise ErroNaCopia("A cópia está incompleta. Nada foi carregado")
            with _sem_valores():
                for coluna in t["colunas"]:
                    _acertar_contador(cursor, t["nome"], coluna)
    try:
        command.upgrade(alembic, "head")
    except SQLAlchemyError as erro:
        raise ErroNaCopia(
            f"Os dados foram carregados, mas a atualização do banco falhou ({type(erro).__name__}). "
            "Eles estão salvos na versão antiga: não restaure de novo e procure ajuda com esta mensagem"
        ) from None
    return manifesto


def _acertar_contador(cursor, tabela: str, coluna: str) -> None:
    """Sem isto, o próximo cadastro repetiria um id que veio na cópia."""
    contador = cursor.execute("SELECT pg_get_serial_sequence(%s, %s)", (tabela, coluna)).fetchone()[0]
    if contador:
        maior = sql.SQL("SELECT setval(%s, coalesce(max({}), 0) + 1, false) FROM {}")
        cursor.execute(maior.format(sql.Identifier(coluna), sql.Identifier(tabela)), (contador,))


def se_faltar(pasta: Path) -> bool:
    """Faz a cópia do dia, se ainda não existir e houver o que guardar."""
    if (pasta / nome_diario(hoje())).exists():
        return False
    with motor.connect() as c:
        # Depois de perder o banco, cópias de um painel vazio tomariam o lugar das boas.
        if not tem_dados_da_pessoa(c, contar_a_conta=False):
            return False
    fazer_a_do_dia(pasta)
    return True


def rodar() -> None:
    registros.configurar()
    registro.info("Cópia diária ligada, com as últimas %d guardadas", config.guardar_copias)
    ultimo_erro = None
    while True:
        try:
            se_faltar(config.pasta_das_copias)
            ultimo_erro = None
        except (CofreFechado, ErroNaCopia, OSError, SQLAlchemyError) as erro:
            # Avisa uma vez por motivo e continua tentando.
            motivo = str(erro) if isinstance(erro, CofreFechado | ErroNaCopia) else type(erro).__name__
            if motivo != ultimo_erro:
                registro.error("A cópia de hoje ainda não foi feita: %s", motivo)
            ultimo_erro = motivo
        time.sleep(VERIFICAR_A_CADA_S)


def principal(argumentos: list[str]) -> int:
    try:
        match argumentos:
            case []:
                rodar()
            case ["agora"]:
                print(f"Cópia pronta: {fazer_agora(config.pasta_das_copias)}")
            case ["restaurar", arquivo]:
                manifesto = restaurar(Path(arquivo))
                linhas = sum(t["linhas"] for t in manifesto["tabelas"])
                feita_em = dia_local(datetime.fromisoformat(manifesto["feita_em"]))
                print(f"Cópia de {feita_em} restaurada, com {linhas} registros.")
            case _:
                print(__doc__)
                return 2
    except (CofreFechado, ErroNaCopia) as erro:
        print(f"{erro}.", file=sys.stderr)
        return 1
    except OperationalError:
        print(
            "O banco não respondeu. Espere alguns segundos e tente de novo. "
            "Se continuar, veja docker compose logs banco.",
            file=sys.stderr,
        )
        return 1
    except (OSError, SQLAlchemyError, CommandError) as erro:
        print(f"Não deu certo ({type(erro).__name__}).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]))
