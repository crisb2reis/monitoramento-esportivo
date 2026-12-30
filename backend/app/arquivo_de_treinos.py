"""Lê uma planilha de treino em .xlsx ou .csv. Só interpreta: não grava nada e nunca executa fórmulas."""

import csv
import io
import logging
import re
import unicodedata
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta
from itertools import islice
from typing import NamedTuple
from zipfile import BadZipFile, ZipFile

from openpyxl import load_workbook

registro = logging.getLogger("app.arquivo_de_treinos")

MAIOR_ARQUIVO = 2 * 1024 * 1024
# Um .xlsx é um zip: pouco conteúdo compactado pode virar muito na memória.
MAIOR_ABERTO = 8 * 1024 * 1024
# Linhas com treino. As vazias, só com formatação, não contam.
MAXIMO_DE_LINHAS = 2000
MAXIMO_DE_COLUNAS = 50
MAXIMO_DE_ABAS = 30
# O máximo do Excel. Sem ele, uma célula em uma linha absurda prenderia a leitura.
ULTIMA_LINHA = 1_048_576
# O título e os dados do atleta costumam vir antes do cabeçalho.
LINHAS_ATE_O_CABECALHO = 20

# Se duas colunas servem para o mesmo campo, vale a que vem antes aqui.
COLUNAS = {
    "data": ("data", "date", "dia"),
    "modalidade": ("modalidade", "esporte", "sport"),
    "nome": ("treino", "nome", "titulo", "atividade", "tipo de treino", "tipo"),
    "distancia": ("distancia", "km", "quilometros", "distance"),
    "duracao": ("duracao", "tempo", "minutos", "duration"),
    "observacoes": ("observacoes", "observacao", "obs", "descricao", "detalhes", "notas"),
}
MODALIDADES = {
    "corrida": {"corrida", "correr", "run", "running"},
    "pedal": {"pedal", "pedalar", "ciclismo", "bike", "bicicleta", "cycling", "ride"},
}
OUTROS_ESPORTES = {"natacao", "nadar", "swim", "musculacao", "academia", "yoga", "pilates", "caminhada"}
DESCANSO = {"descanso", "folga", "off", "rest", "day off", "descanso total"}
DIAS = ("segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo")
METROS = {"": 1000, "km": 1000, "k": 1000, "quilometros": 1000, "m": 1, "metros": 1}
SEGUNDOS = {"": 60, "m": 60, "min": 60, "minuto": 60, "minutos": 60, "h": 3600, "hora": 3600, "horas": 3600}
UNIDADES = {"km", "m", "metros", "min", "minutos", "h", "horas"}
MODALIDADE = "A modalidade precisa ser corrida ou pedal"
DURACAO = "Escreva a duração como 45 min ou 1h30"


GRANDE_DEMAIS = f"A planilha passa de {MAXIMO_DE_LINHAS} linhas. Divida em arquivos menores"


class ArquivoRecusado(Exception):
    """A mensagem vai para a tela."""


class Aba(NamedTuple):
    # Vazio no CSV
    nome: str
    # Número da linha no arquivo e células. As linhas vazias ficam de fora.
    linhas: list[tuple[int, list]]


class Linha(NamedTuple):
    aba: str
    numero: int
    campos: dict
    erros: list[str]


class Lido(NamedTuple):
    linhas: list[Linha]
    avisos: list[str]
    descansos: int


def simples(valor: object) -> str:
    """Sem acentos, maiúsculas nem espaços repetidos."""
    sem_acento = unicodedata.normalize("NFKD", str(valor or "")).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


# Do arquivo para uma tabela de células


def com_conteudo(linhas: Iterable[Iterable]) -> list[tuple[int, list]]:
    cheias = []
    for numero, linha in enumerate(islice(linhas, ULTIMA_LINHA), start=1):
        celulas = list(linha)
        if any(c is not None and str(c).strip() for c in celulas):
            cheias.append((numero, celulas))
        if len(cheias) > MAXIMO_DE_LINHAS + LINHAS_ATE_O_CABECALHO:
            # Uma a mais já basta para recusar depois, se esta for a tabela escolhida.
            break
    return cheias


def abas_do(conteudo: bytes) -> list[Aba]:
    """No CSV, uma para cada separador possível."""
    if len(conteudo) > MAIOR_ARQUIVO:
        raise ArquivoRecusado("O arquivo passa de 2 MB. Deixe só a planilha de treino, sem imagens")
    if not conteudo.strip():
        raise ArquivoRecusado("O arquivo está vazio")
    if conteudo.startswith(b"\xd0\xcf\x11\xe0"):
        raise ArquivoRecusado("O arquivo é um .xls antigo ou tem senha. Salve como .xlsx, sem senha")
    return do_excel(conteudo) if conteudo.startswith(b"PK") else do_csv(conteudo)


def do_excel(conteudo: bytes) -> list[Aba]:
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
        visiveis = [aba for aba in livro.worksheets if aba.sheet_state == "visible"]
        if len(visiveis) > MAXIMO_DE_ABAS:
            raise ArquivoRecusado(f"A planilha passa de {MAXIMO_DE_ABAS} abas. Deixe só as que têm treinos")
        abas = []
        for aba in visiveis:
            # O tamanho anotado no arquivo pode estar errado.
            aba.reset_dimensions()
            linhas = aba.iter_rows(max_col=MAXIMO_DE_COLUNAS, values_only=True)
            abas.append(Aba(aba.title, com_conteudo(linhas)))
    except ArquivoRecusado:
        raise
    except Exception as erro:
        # O openpyxl não tem um erro próprio: cada defeito do arquivo aparece como uma exceção diferente.
        registro.info("Planilha recusada: %s", type(erro).__name__)
        raise ArquivoRecusado("Não deu para abrir a planilha. Salve como .xlsx ou .csv") from None
    return abas


def do_csv(conteudo: bytes) -> list[Aba]:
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
    abas = []
    for separador in ";,\t":
        try:
            leitor = csv.reader(io.StringIO(texto, newline=""), delimiter=separador)
            abas.append(Aba("", com_conteudo(leitor)))
        except csv.Error:
            continue
    return abas


# Cabeçalho


class Cabecalho(NamedTuple):
    # Posição e unidade de cada coluna conhecida
    colunas: dict[str, tuple[int, str]]
    sobras: list[str]
    largura: int
    # Colunas que dizem que treino é: a do nome e as parecidas, como Tipo
    do_nome: list[int]


def nome_e_unidade(celula: object) -> tuple[str, str]:
    """ "Distância (km)", "Distância km" e "Distância em km:" → ("distancia", "km")"""
    texto = simples(celula).replace("(opcional)", "").strip(" :*")
    if m := re.fullmatch(r"(.+?)\s*\((.*?)\.?\)", texto):
        return m[1], m[2].strip()
    palavras = texto.rstrip(".").split()
    if len(palavras) > 1 and palavras[-1] in UNIDADES:
        return " ".join(palavras[:-1]).removesuffix(" em"), palavras[-1]
    return texto, {"minutos": "min", "km": "km"}.get(texto, "")


def ler_cabecalho(linha: list) -> Cabecalho:
    vistas = [(i, *nome_e_unidade(c)) for i, c in enumerate(linha) if simples(c)]
    colunas = {}
    for campo, nomes in COLUNAS.items():
        servem = [(nomes.index(nome), i, unidade) for i, nome, unidade in vistas if nome in nomes]
        if servem:
            _, i, unidade = min(servem)
            colunas[campo] = (i, unidade)
    usadas = {i for i, _ in colunas.values()}
    sobras = [" ".join(str(linha[i]).split())[:40] for i, *_ in vistas if i not in usadas]
    do_nome = [i for i, nome, _ in vistas if nome in COLUNAS["nome"]]
    return Cabecalho(colunas, sobras, len(linha), do_nome)


def achar_cabecalho(aba: Aba) -> tuple[int, Cabecalho] | None:
    candidatos = [(i, ler_cabecalho(x)) for i, (_, x) in enumerate(aba.linhas[:LINHAS_ATE_O_CABECALHO])]
    # Só a data não basta: poderia ser o cabeçalho de qualquer outra tabela.
    servem = [c for c in candidatos if "data" in c[1].colunas and len(c[1].colunas) > 1]
    return max(servem, key=lambda c: len(c[1].colunas), default=None)


def em_grade(aba: Aba) -> bool:
    for _, linha in aba.linhas[:LINHAS_ATE_O_CABECALHO]:
        nomes = [simples(c) for c in linha]
        if sum(any(n.startswith(d) or n == d[:3] for n in nomes) for d in DIAS) >= 4:
            return True
    return False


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


def modalidade_no_texto(texto: str) -> str | None:
    """ "Corrida de rua" → corrida. Vazio quando não cita nenhuma ou cita as duas."""
    palavras = set(re.findall(r"[a-z]+", texto))
    citadas = [m for m, nomes in MODALIDADES.items() if palavras & nomes]
    return citadas[0] if len(citadas) == 1 else None


def ler_modalidade(v: object) -> str:
    achada = modalidade_no_texto(simples(v))
    if achada is None:
        raise ValueError(MODALIDADE)
    return achada


def deduzir_modalidade(textos: list[str], padrao: str) -> str:
    """Sem a coluna, vale o que o treino diz. Outro esporte não pode entrar como corrida nem pedal."""
    texto = " ".join(textos)
    achada = modalidade_no_texto(texto)
    if achada is None and set(re.findall(r"[a-z]+", texto)) & OUTROS_ESPORTES:
        raise ValueError(MODALIDADE)
    return achada or padrao


def ler_quantia(texto: str) -> float:
    """ "10,5" e "10.5" → 10.5; "1.200" → 1200"""
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", texto):
        texto = texto.replace(".", "")
    return float(texto.replace(",", "."))


def eh_numero(v: object) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool) and abs(v) < 1e12


def ler_distancia(v: object, unidade: str) -> int | None:
    """Em metros."""
    if eh_numero(v):
        numero = float(v)
    else:
        texto = simples(v)
        if texto in ("", "-"):
            return None
        m = re.fullmatch(r"(\d[\d.,]*)\s*(km|k|quilometros|m|metros)?", texto)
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
        raise ValueError(DURACAO)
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
        if m := re.fullmatch(r"(\d{1,3}):([0-5]\d)(?::([0-5]\d))?\s*(?:h|horas?)?", texto):
            if m[3] is None and int(m[1]) >= 10:
                # 45:00 costuma ser 45 minutos, e não 45 horas. Melhor perguntar.
                raise ValueError(f"A duração {texto} pode ser horas ou minutos. {DURACAO}")
            return int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3] or 0) or None
        if m := re.fullmatch(r"(\d{1,3})\s*h(?:oras?)?\s*(?:e\s*)?([0-5]?\d)\s*(?:m|min|minutos?)?", texto):
            return int(m[1]) * 3600 + int(m[2]) * 60 or None
        m = re.fullmatch(r"(\d[\d.,]*)\s*(h|horas?|m|min|minutos?)?", texto)
        try:
            numero = ler_quantia(m[1]) if m else None
        except ValueError:
            numero = None
        if numero is None:
            raise ValueError(DURACAO)
        unidade = m[2] or unidade
    if unidade not in SEGUNDOS:
        raise ValueError("Use minutos ou horas na coluna da duração")
    if not unidade and 0 < numero < 5:
        # 1,5 deve ser hora e meia, e não um minuto e meio.
        raise ValueError(f"Falta dizer se a duração está em horas ou minutos. {DURACAO}")
    return round(min(numero * SEGUNDOS[unidade], 1e9)) or None


def ler(conteudo: bytes, esporte: str | None = None) -> Lido:
    """Com um esporte só no plano, ele vale para o treino que não diz nenhum. Sem isso, vale a corrida."""
    abas = abas_do(conteudo)
    achadas = [(aba, *achado) for aba in abas if (achado := achar_cabecalho(aba))]
    if not achadas and any(map(em_grade, abas)):
        raise ArquivoRecusado(
            "A planilha tem uma coluna por dia da semana. Passe os treinos para o modelo, um por linha"
        )
    if not achadas:
        raise ArquivoRecusado(
            "Não achei o cabeçalho. A planilha precisa das colunas Data e Treino, como no modelo"
        )
    if not achadas[0][0].nome:
        # No CSV, o separador certo é o que separa mais colunas.
        achadas = [max(achadas, key=lambda a: len(a[2].colunas))]
        abas = [achadas[0][0]]
    avisos = []
    if len(achadas) > 1:
        avisos.append(f"Abas lidas: {', '.join(aba.nome for aba, *_ in achadas)}")
    if fora := [a.nome for a in abas if a.linhas and all(a is not lida for lida, *_ in achadas)]:
        avisos.append(f"Abas não lidas, por falta de cabeçalho: {', '.join(fora)}")
    if any("modalidade" not in c.colunas for *_, c in achadas):
        avisos.append(
            f"Sem a coluna Modalidade, o treino que não diz o esporte entra como {esporte}"
            if esporte
            else "Sem a coluna Modalidade, só entra como pedal o treino que diz pedal, bike ou ciclismo"
        )
    if sobras := list(dict.fromkeys(s for *_, c in achadas for s in c.sobras)):
        avisos.append(f"Colunas não usadas: {', '.join(sobras)}")
    linhas, descansos, repetidas = [], 0, 0
    for aba, inicio, cabecalho in achadas:
        if len(aba.linhas) - inicio - 1 > MAXIMO_DE_LINHAS:
            raise ArquivoRecusado(GRANDE_DEMAIS)
        # Um resumo costuma repetir os treinos das outras abas.
        antes = [x.campos for x in linhas if not x.erros]
        for numero, celulas in aba.linhas[inicio + 1 :]:
            lida = ler_linha(cabecalho, celulas, cortada=not aba.nome, padrao=esporte or "corrida")
            if lida is None:
                descansos += 1
            elif lida and not lida[1] and lida[0] in antes:
                repetidas += 1
            elif lida:
                linhas.append(Linha(aba.nome if len(achadas) > 1 else "", numero, *lida))
            if len(linhas) > MAXIMO_DE_LINHAS:
                raise ArquivoRecusado(GRANDE_DEMAIS)
    if repetidas:
        avisos.append(f"Treinos iguais em mais de uma aba, que entram uma vez só: {repetidas}")
    return Lido(linhas, avisos, descansos)


def ler_linha(
    cabecalho: Cabecalho, celulas: list, cortada: bool, padrao: str
) -> tuple[dict, list[str]] | tuple[()] | None:
    """Os campos e os erros. Nada quando a linha é de descanso, e () quando não tem nenhum dado."""
    colunas = cabecalho.colunas

    def celula(campo: str) -> object:
        i = colunas[campo][0] if campo in colunas else len(celulas)
        return celulas[i] if i < len(celulas) else None

    def texto(campo: str) -> str:
        v = celula(campo)
        return "" if v is None else str(v).strip()

    preenchidos = {c for c in colunas if texto(c)}
    if not preenchidos:
        return ()
    # Um dia sem nada escrito também é descanso.
    if preenchidos == {"data"} or {simples(celula(c)) for c in ("nome", "modalidade")} & DESCANSO:
        return None
    campos: dict = {"nome": texto("nome"), "observacoes": texto("observacoes")}
    erros = []
    # Em um CSV com vírgulas, 10,5 sem aspas empurra o resto da linha para a coluna seguinte.
    if cortada and any(str(c).strip() for c in celulas[cabecalho.largura :]):
        erros.append(
            "A linha tem mais colunas que o cabeçalho. Confira as vírgulas dos números ou salve como .xlsx"
        )
    leitores = {
        "data": lambda: ler_data(celula("data")),
        "modalidade": lambda: (
            ler_modalidade(celula("modalidade"))
            if "modalidade" in colunas
            else deduzir_modalidade(
                [simples(celulas[i]) for i in cabecalho.do_nome if i < len(celulas)], padrao
            )
        ),
        "distancia_m": lambda: ler_distancia(celula("distancia"), colunas.get("distancia", (0, ""))[1]),
        "duracao_s": lambda: ler_duracao(celula("duracao"), colunas.get("duracao", (0, ""))[1]),
    }
    for campo, leitor in leitores.items():
        try:
            campos[campo] = leitor()
        except ValueError as erro:
            erros.append(str(erro))
    return campos, erros
