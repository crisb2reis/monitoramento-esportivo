"""Lê uma planilha de treino em .xlsx ou .csv. Só interpreta: não grava nada e nunca executa fórmulas."""

import csv
import io
import logging
import re
import unicodedata
from collections.abc import Iterator
from datetime import date, datetime, time, timedelta
from itertools import islice
from math import isfinite
from zipfile import BadZipFile, ZipFile

from openpyxl import load_workbook

registro = logging.getLogger("app.arquivo_de_treinos")

MAIOR_ARQUIVO = 2 * 1024 * 1024
# Um .xlsx é um zip: pouco conteúdo compactado pode virar muito na memória.
MAIOR_ABERTO = 30 * 1024 * 1024
MAXIMO_DE_LINHAS = 2000
MAXIMO_DE_COLUNAS = 50
# O título e os dados do atleta costumam vir antes do cabeçalho.
LINHAS_ATE_O_CABECALHO = 20

COLUNAS = {
    "data": ("data", "dia", "date"),
    "modalidade": ("modalidade", "esporte", "sport"),
    "nome": ("treino", "nome", "titulo", "atividade", "tipo", "tipo de treino"),
    "distancia": ("distancia", "km", "quilometros", "distance"),
    "duracao": ("duracao", "tempo", "minutos", "duration"),
    "observacoes": ("observacoes", "observacao", "obs", "descricao", "detalhes", "notas"),
}
MODALIDADES = {
    "corrida": ("corrida", "correr", "run", "running"),
    "pedal": ("pedal", "ciclismo", "bike", "bicicleta", "cycling", "ride"),
}
DESCANSO = {"descanso", "folga", "off", "rest", "day off", "descanso total"}
DIAS = ("segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo")
METROS = {"": 1000, "km": 1000, "quilometros": 1000, "m": 1, "metros": 1}
SEGUNDOS = {"": 60, "min": 60, "minutos": 60, "h": 3600, "horas": 3600}


class ArquivoRecusado(Exception):
    """A mensagem vai para a tela."""


def simples(valor: object) -> str:
    """Sem acentos, maiúsculas nem espaços repetidos."""
    sem_acento = unicodedata.normalize("NFKD", str(valor or "")).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


# Do arquivo para uma tabela de células


def tabelas(conteudo: bytes) -> Iterator[list[list]]:
    """Uma tabela por aba, ou uma por separador possível no CSV."""
    if len(conteudo) > MAIOR_ARQUIVO:
        raise ArquivoRecusado("O arquivo passa de 2 MB. Deixe só a planilha de treino, sem imagens")
    if not conteudo.strip():
        raise ArquivoRecusado("O arquivo está vazio")
    if conteudo.startswith(b"\xd0\xcf\x11\xe0"):
        raise ArquivoRecusado("O arquivo é um .xls antigo ou tem senha. Salve como .xlsx, sem senha")
    return do_excel(conteudo) if conteudo.startswith(b"PK") else do_csv(conteudo)


def do_excel(conteudo: bytes) -> Iterator[list[list]]:
    try:
        with ZipFile(io.BytesIO(conteudo)) as z:
            aberto = sum(i.file_size for i in z.infolist())
    except BadZipFile:
        raise ArquivoRecusado("O arquivo está danificado. Salve de novo e tente outra vez") from None
    if aberto > MAIOR_ABERTO:
        raise ArquivoRecusado("A planilha é grande demais. Deixe só a aba com os treinos")
    try:
        # data_only: o último valor calculado pelo Excel, no lugar da fórmula.
        livro = load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True, keep_links=False)
        lidas = []
        for aba in livro.worksheets:
            # O tamanho anotado no arquivo pode estar errado.
            aba.reset_dimensions()
            linhas = aba.iter_rows(max_col=MAXIMO_DE_COLUNAS, values_only=True)
            lidas.append([list(linha) for linha in islice(linhas, MAXIMO_DE_LINHAS + 1)])
    except Exception as erro:
        # O openpyxl não tem um erro próprio: cada defeito do arquivo aparece como uma exceção diferente.
        registro.info("Planilha recusada: %s", type(erro).__name__)
        raise ArquivoRecusado("Não deu para abrir a planilha. Salve como .xlsx ou .csv") from None
    return iter(lidas)


def do_csv(conteudo: bytes) -> Iterator[list[list]]:
    if conteudo.startswith((b"\xff\xfe", b"\xfe\xff")):
        texto = conteudo.decode("utf-16", "replace")
    else:
        try:
            texto = conteudo.decode("utf-8-sig")
        except UnicodeDecodeError:
            # O Excel em português salva assim quando a pessoa escolhe só "CSV".
            texto = conteudo.decode("cp1252", "replace")
    if conteudo.startswith(b"%PDF") or "\0" in texto:
        raise ArquivoRecusado("Este arquivo não é uma planilha. Envie um .xlsx ou .csv")
    for separador in ";,\t":
        try:
            leitor = csv.reader(io.StringIO(texto, newline=""), delimiter=separador)
            yield list(islice(leitor, MAXIMO_DE_LINHAS + 1))
        except csv.Error:
            continue


# Cabeçalho


def ler_cabecalho(linha: list) -> tuple[dict[str, tuple[int, str]], list[str]]:
    """Posição e unidade de cada coluna conhecida, e os nomes das que sobraram."""
    achadas: dict[str, tuple[int, str]] = {}
    sobras = []
    for i, celula in enumerate(linha):
        inteiro = simples(celula)
        if not inteiro:
            continue
        nome, _, unidade = inteiro.partition("(")
        nome, unidade = nome.strip(" :*"), unidade.rstrip(") ").strip()
        campo = next((c for c, nomes in COLUNAS.items() if nome in nomes), None)
        if campo is None or campo in achadas:
            sobras.append(str(celula).strip()[:40])
        else:
            achadas[campo] = (i, {"minutos": "min", "km": "km"}.get(nome, unidade))
    return achadas, sobras


def achar_tabela(conteudo: bytes) -> tuple[list[list], int, dict[str, tuple[int, str]], list[str]]:
    melhor = None
    em_grade = False
    for tabela in tabelas(conteudo):
        for i, linha in enumerate(tabela[:LINHAS_ATE_O_CABECALHO]):
            colunas, sobras = ler_cabecalho(linha)
            nomes = [simples(c) for c in linha]
            em_grade |= sum(any(n.startswith(d) or n == d[:3] for n in nomes) for d in DIAS) >= 4
            # Só a data não basta: poderia ser o cabeçalho de qualquer outra tabela.
            if "data" in colunas and len(colunas) > 1 and (melhor is None or len(colunas) > len(melhor[2])):
                melhor = (tabela, i, colunas, sobras)
    if melhor:
        return melhor
    if em_grade:
        raise ArquivoRecusado(
            "A planilha tem uma coluna por dia da semana. Passe os treinos para o modelo, um por linha"
        )
    raise ArquivoRecusado(
        "Não achei o cabeçalho. A planilha precisa das colunas Data e Treino, como no modelo"
    )


# Células


def ler_data(v: object) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    # "seg, 04/01/2027" e "2027-01-04 00:00:00" também aparecem.
    texto = str(v or "").strip()
    if m := re.search(r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)", texto):
        ano, mes, dia = map(int, m.groups())
    elif m := re.search(r"(?<!\d)(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})(?!\d)", texto):
        dia, mes, ano = map(int, m.groups())
        ano += 2000 if ano < 100 else 0
    else:
        raise ValueError("Escreva a data com o ano, como 05/01/2027")
    try:
        return date(ano, mes, dia)
    except ValueError:
        raise ValueError(f"A data {texto[:20]} não existe") from None


def ler_modalidade(v: object) -> str:
    texto = simples(v)
    achada = next((m for m, nomes in MODALIDADES.items() if texto in nomes), None)
    if achada is None:
        raise ValueError("A modalidade precisa ser corrida ou pedal")
    return achada


def ler_quantia(texto: str) -> float:
    """ "10,5" e "10.5" → 10.5; "1.200" → 1200"""
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", texto):
        texto = texto.replace(".", "")
    return float(texto.replace(",", "."))


def eh_numero(v: object) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool) and isfinite(v)


def ler_distancia(v: object, unidade: str) -> int | None:
    """Em metros."""
    if eh_numero(v):
        numero = float(v)
    else:
        texto = simples(v)
        if texto in ("", "-"):
            return None
        m = re.fullmatch(r"(\d[\d.,]*)\s*(km|quilometros|m|metros)?", texto)
        try:
            numero = ler_quantia(m[1]) if m else None
        except ValueError:
            numero = None
        if numero is None:
            raise ValueError("Escreva a distância em km, como 10,5")
        unidade = m[2] or unidade
    if unidade not in METROS:
        raise ValueError("Use km ou metros na coluna da distância")
    # Zero é como muita gente escreve "sem distância".
    return round(min(numero * METROS[unidade], 1e9)) or None


def ler_duracao(v: object, unidade: str) -> int | None:
    """Em segundos."""
    if isinstance(v, datetime):
        raise ValueError("Escreva a duração como 45 min ou 1h30")
    if isinstance(v, time):
        return v.hour * 3600 + v.minute * 60 + v.second or None
    if isinstance(v, timedelta):
        return round(v.total_seconds()) or None
    if eh_numero(v):
        numero = float(v)
    else:
        texto = simples(v).replace("'", "min")
        if texto in ("", "-"):
            return None
        # 1:30 é uma hora e meia, como o Excel entende.
        if m := re.fullmatch(r"(\d{1,3}):([0-5]\d)(?::([0-5]\d))?", texto):
            return int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3] or 0) or None
        if m := re.fullmatch(
            r"(\d{1,3})\s*h(?:oras?)?\s*(?:e\s*)?(?:([0-5]?\d)\s*(?:m|min|minutos)?)?", texto
        ):
            return int(m[1]) * 3600 + int(m[2] or 0) * 60 or None
        m = re.fullmatch(r"(\d[\d.,]*)\s*(min|minutos?|m)?", texto)
        try:
            numero = ler_quantia(m[1]) if m else None
        except ValueError:
            numero = None
        if numero is None:
            raise ValueError("Escreva a duração como 45 min ou 1h30")
        unidade = "min" if m[2] else unidade
    if unidade not in SEGUNDOS:
        raise ValueError("Use minutos ou horas na coluna da duração")
    return round(min(numero * SEGUNDOS[unidade], 1e9)) or None


def ler(conteudo: bytes) -> tuple[list[tuple[int, dict, list[str]]], list[str], int]:
    """As linhas com treino (número, campos e erros), os avisos e quantas linhas de descanso foram puladas."""
    tabela, inicio, colunas, sobras = achar_tabela(conteudo)
    avisos = []
    if len(tabela) > MAXIMO_DE_LINHAS:
        raise ArquivoRecusado(f"A planilha passa de {MAXIMO_DE_LINHAS} linhas. Divida em arquivos menores")
    if "modalidade" not in colunas:
        avisos.append("Sem a coluna Modalidade, todos os treinos entram como corrida")
    if sobras:
        avisos.append(f"Colunas não usadas: {', '.join(sobras)}")
    linhas = []
    descansos = 0
    for numero, linha in enumerate(tabela[inicio + 1 :], start=inicio + 2):

        def celula(campo: str, linha=linha) -> tuple[object, str]:
            i, unidade = colunas.get(campo, (-1, ""))
            return (linha[i] if 0 <= i < len(linha) else None), unidade

        preenchidos = {c for c in colunas if str(celula(c)[0] if celula(c)[0] is not None else "").strip()}
        if not preenchidos:
            continue
        # Um dia sem nada escrito também é descanso.
        if preenchidos == {"data"} or {simples(celula(c)[0]) for c in ("nome", "modalidade")} & DESCANSO:
            descansos += 1
            continue
        campos: dict = {}
        erros = []
        leitores = {
            "data": lambda v, _: ler_data(v),
            "modalidade": lambda v, _: ler_modalidade(v) if "modalidade" in colunas else "corrida",
            "distancia_m": ler_distancia,
            "duracao_s": ler_duracao,
        }
        for campo, leitor in leitores.items():
            try:
                campos[campo] = leitor(*celula(campo.rpartition("_")[0] or campo))
            except ValueError as erro:
                erros.append(str(erro))
        for campo in ("nome", "observacoes"):
            valor = celula(campo)[0]
            campos[campo] = "" if valor is None else str(valor).strip()
        linhas.append((numero, campos, erros))
    return linhas, avisos, descansos
