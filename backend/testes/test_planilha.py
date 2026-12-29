"""Planilha de treino: arquivo, cadastro e o que foi cumprido. Todos os treinos são inventados."""

import io
from datetime import date, datetime, time, timedelta
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from openpyxl import Workbook

from app import datas
from app.arquivo_de_treinos import MAXIMO_DE_LINHAS, ler_data, ler_distancia, ler_duracao
from app.modelos import Atividade, Noite, Progresso

HOJE = date(2027, 1, 6)  # quarta-feira
RODAGEM = {
    "data": "2027-01-05",
    "modalidade": "corrida",
    "nome": "Rodagem leve",
    "distancia_m": 8000,
    "duracao_s": 3000,
    "observacoes": "Conversando",
}


@pytest.fixture(autouse=True)
def dia(monkeypatch):
    monkeypatch.setattr(datas, "hoje", lambda: HOJE)


def excel(*linhas, aba_antes=()) -> bytes:
    livro = Workbook()
    aba = livro.active
    if aba_antes:
        for linha in aba_antes:
            aba.append(linha)
        aba = livro.create_sheet("Treinos")
    for linha in linhas:
        aba.append(linha)
    saida = io.BytesIO()
    livro.save(saida)
    return saida.getvalue()


def enviar(api, conteudo: bytes | str):
    corpo = conteudo.encode() if isinstance(conteudo, str) else conteudo
    return api.post(
        "/api/planilha/leitura", content=corpo, headers={"Content-Type": "application/octet-stream"}
    )


def ver(api, semana="2027-01-05") -> dict:
    return api.get("/api/planilha", params={"semana": semana}).json()


def treinos(api, semana="2027-01-05") -> list[dict]:
    return [t for d in ver(api, semana)["dias"] for t in d["treinos"]]


def correr(s, dia: str, modalidade="corrida", km=8):
    s.add(
        Atividade(
            origem="garmin",
            id_origem=f"{dia}{modalidade}{km}",
            modalidade=modalidade,
            nome="Treino",
            data_local=date.fromisoformat(dia),
            duracao_s=3000,
            distancia_m=km * 1000,
        )
    )
    s.flush()


# Arquivo


def test_le_o_excel_com_titulo_antes_abas_e_tipos_do_excel(api):
    r = enviar(
        api,
        excel(
            ["Plano de janeiro"],
            [],
            ["DISTÂNCIA (km)", "Data", "Treino", "Modalidade", "Duração", "Observações", "Pace"],
            [10.5, datetime(2027, 1, 5), "Longão", "Corrida", time(1, 5), "Água", "6:00"],
            [None, date(2027, 1, 6), "Descanso", None, None, None, None],
            [40, "07/01/2027", None, "BIKE", timedelta(hours=2), None, None],
            aba_antes=[["Instruções"], ["Leia antes"]],
        ),
    )
    assert r.status_code == 200
    um = {"data": "2027-01-05", "modalidade": "corrida", "nome": "Longão", "distancia_m": 10_500}
    dois = {"data": "2027-01-07", "modalidade": "pedal", "nome": "Pedal", "distancia_m": 40_000}
    assert r.json() == {
        "treinos": [
            um | {"duracao_s": 3900, "observacoes": "Água"},
            dois | {"duracao_s": 7200, "observacoes": None},
        ],
        "recusadas": [],
        "avisos": ["Abas não lidas, por falta de cabeçalho: Sheet", "Colunas não usadas: Pace"],
        "descansos": 1,
    }
    assert ver(api)["total"] == 0


@pytest.mark.parametrize("codificacao", ["utf-8", "utf-8-sig", "cp1252", "utf-16"])
@pytest.mark.parametrize("separador", [";", ",", "\t"])
def test_le_o_csv_em_cada_codificacao_e_separador(api, codificacao, separador):
    cabecalho = "Data|Treino|Distância|Duração\r\n"
    texto = cabecalho + '05/01/27|"Ritmo; leve, sim"|"10,5 km"|1h30\r\n\r\n06/01/2027|Off||\r\n'
    r = enviar(api, texto.replace("|", separador).encode(codificacao)).json()
    assert [(t["nome"], t["distancia_m"], t["duracao_s"]) for t in r["treinos"]] == [
        ("Ritmo; leve, sim", 10_500, 5400)
    ]
    assert r["descansos"] == 1
    assert r["avisos"] == [
        "Sem a coluna Modalidade, só entra como pedal o treino que diz pedal, bike ou ciclismo"
    ]


def test_cada_linha_errada_diz_o_numero_e_o_motivo(api):
    r = enviar(
        api,
        "Data;Modalidade;Treino;Distância;Duração\n"
        "05/01/2027;corrida;certo;8;50\n"
        "31/02/2027;corrida;dia que não existe;8;50\n"
        "\n"
        "06/01;natação;tudo errado;oito;rápido\n"
        "06/01/2031;corrida;longe;8;50\n"
        "06/01/2027;corrida;longa;800;50\n",
    ).json()
    assert [t["nome"] for t in r["treinos"]] == ["certo"]
    motivos = {x["linha"]: x["motivo"] for x in r["recusadas"]}
    assert list(motivos) == [3, 5, 6, 7]
    assert motivos[3] == "A data 31/02/2027 não existe"
    assert motivos[5].count(". ") == 3
    assert "2 anos" in motivos[6] and "500 km" in motivos[7]


@pytest.mark.parametrize(
    ("conteudo", "trecho"),
    [
        (b"", "vazio"),
        (b"  \n", "vazio"),
        (b"%PDF-1.7 qualquer", "não é uma planilha"),
        (b"\x89PNG\x00\x01", "não é uma planilha"),
        (b"\xd0\xcf\x11\xe0resto", ".xls antigo"),
        (b"PK\x03\x04quebrado", "danificado"),
        (b"Data;Treino\n" + b"x" * 2 * 1024 * 1024, "2 MB"),
        (b"Nome;Valor\na;1\n", "cabeçalho"),
        (b"Data;Valor\n05/01/2027;1\n", "cabeçalho"),
        ("Semana;Seg;Ter;Qua;Qui;Sex;Sáb;Dom\n1;5 km;;8 km;;;;15 km\n".encode(), "por dia da semana"),
        (b"Data;Treino\n;\n", "nenhum treino"),
        (b"Data;Treino\n" + b"05/01/2027;x\n" * (MAXIMO_DE_LINHAS + 1), "2000 linhas"),
    ],
)
def test_arquivo_recusado_explica_o_motivo(api, conteudo, trecho):
    r = enviar(api, conteudo)
    assert r.status_code == 422
    assert trecho in r.json()["detail"]


def zipado(**arquivos) -> bytes:
    saida = io.BytesIO()
    with ZipFile(saida, "w", ZIP_DEFLATED) as z:
        for nome, conteudo in arquivos.items():
            z.writestr(nome, conteudo)
    return saida.getvalue()


def test_zip_que_nao_e_planilha_ou_que_cresce_demais(api):
    assert "Não deu para abrir" in enviar(api, zipado(foto="x")).json()["detail"]
    assert "grande demais" in enviar(api, zipado(bomba=b"0" * 9 * 1024 * 1024)).json()["detail"]


def test_entidades_do_xml_nao_sao_abertas(api):
    """O ataque em que poucas linhas de XML enchem a memória."""
    original = excel(["Data", "Treino"], ["05/01/2027", "x"])
    saida = io.BytesIO()
    with ZipFile(io.BytesIO(original)) as de, ZipFile(saida, "w") as para:
        for nome in de.namelist():
            conteudo = de.read(nome)
            if nome == "xl/workbook.xml":
                conteudo = b'<!DOCTYPE a [<!ENTITY b "ha">]>' + conteudo
            para.writestr(nome, conteudo)
    assert "Não deu para abrir" in enviar(api, saida.getvalue()).json()["detail"]


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("5/1/2027", date(2027, 1, 5)),
        ("ter, 05-01-27", date(2027, 1, 5)),
        ("2027-01-05 00:00:00", date(2027, 1, 5)),
        ("05/01", None),
        ("amanhã", None),
        (46_000, None),
    ],
)
def test_datas(texto, esperado):
    if esperado is None:
        with pytest.raises(ValueError, match="com o ano"):
            ler_data(texto)
    else:
        assert ler_data(texto) == esperado


@pytest.mark.parametrize(
    ("valor", "unidade", "metros"),
    [
        ("10,5", "", 10_500),
        ("10.5 km", "", 10_500),
        (8, "km", 8000),
        ("400 m", "km", 400),
        ("10k", "", 10_000),
        ("1.200", "m", 1200),
        (400.0, "metros", 400),
        (0, "", None),
        ("-", "", None),
        (None, "", None),
        (10**400, "", 10**9),
    ],
)
def test_distancias(valor, unidade, metros):
    assert ler_distancia(valor, unidade) == metros


@pytest.mark.parametrize(
    ("valor", "unidade", "segundos"),
    [
        ("45", "", 2700),
        ("45 min", "h", 2700),
        ("45'", "", 2700),
        (1.5, "h", 5400),
        ("1h", "", 3600),
        ("1h30", "", 5400),
        ("1 h 05 min", "", 3900),
        ("1:30", "", 5400),
        ("0:45:30", "", 2730),
        ("1,5h", "", 5400),
        ("1:30h", "", 5400),
        ("2 horas", "min", 7200),
        (time(0, 50), "", 3000),
        (0, "", None),
        (None, "", None),
    ],
)
def test_duracoes(valor, unidade, segundos):
    assert ler_duracao(valor, unidade) == segundos


@pytest.mark.parametrize("valor", ["1,2,3", "dez", float("nan"), "10 mi", True])
def test_numeros_que_nao_da_para_entender(valor):
    with pytest.raises(ValueError, match="Escreva a distância"):
        ler_distancia(valor, "")
    with pytest.raises(ValueError, match="Escreva a duração"):
        ler_duracao(valor, "")


def test_unidade_desconhecida_no_cabecalho():
    with pytest.raises(ValueError, match="Use km"):
        ler_distancia(10, "mi")
    with pytest.raises(ValueError, match="Use minutos"):
        ler_duracao(10, "seg")


@pytest.mark.parametrize("valor", ["45:00", 1.5, "1,5"])
def test_duracao_que_pode_ser_horas_ou_minutos_e_recusada(valor):
    with pytest.raises(ValueError, match="horas ou"):
        ler_duracao(valor, "")


def test_le_todas_as_abas_visiveis_com_treinos(api):
    livro = Workbook()
    for i, nome in enumerate(("Jan", "Fev", "Resumo", "Oculta")):
        aba = livro.active if i == 0 else livro.create_sheet()
        aba.title = nome
        aba.append(["Total", 10] if nome == "Resumo" else ["Data", "Treino"])
        aba.append([f"0{i + 1}/02/2027", nome])
    livro["Oculta"].sheet_state = "hidden"
    livro["Fev"].append(["31/02/2027", "x"])
    livro["Fev"].append(["01/02/2027", "Jan"])
    saida = io.BytesIO()
    livro.save(saida)
    r = enviar(api, saida.getvalue()).json()
    assert [t["nome"] for t in r["treinos"]] == ["Jan", "Fev"]
    assert r["avisos"][:2] == ["Abas lidas: Jan, Fev", "Abas não lidas, por falta de cabeçalho: Resumo"]
    assert r["avisos"][-1].endswith("uma vez só: 1")
    assert [(x["aba"], x["linha"]) for x in r["recusadas"]] == [("Fev", 3)]


def test_escolhe_a_melhor_coluna_e_entende_a_unidade_do_cabecalho(api):
    r = enviar(
        api,
        "Dia;Data;Tipo;Treino;Distância m;Duração (min.)\nterça;05/01/2027;Qualidade;6x800;4800;50\n",
    ).json()
    assert [(t["nome"], t["distancia_m"], t["duracao_s"]) for t in r["treinos"]] == [("6x800", 4800, 3000)]
    assert r["avisos"][-1] == "Colunas não usadas: Dia, Tipo"


def test_sem_a_coluna_modalidade_outro_esporte_nao_vira_corrida(api):
    r = enviar(
        api,
        "Data;Atividade;Km;Obs\n05/01/2027;Pedal leve;40\n06/01/2027;Natação;2\n07/01/2027;Longão;9;Sem bike",
    ).json()
    assert [t["modalidade"] for t in r["treinos"]] == ["pedal", "corrida"]
    assert [x["linha"] for x in r["recusadas"]] == [3]
    r = enviar(api, "Data;Modalidade\n05/01/2027;Corrida de rua\n06/01/2027;corrida ou pedal\n").json()
    assert (len(r["treinos"]), len(r["recusadas"])) == (1, 1)


def test_linhas_vazias_nao_contam_e_quebras_na_celula_sao_aceitas(api):
    r = enviar(
        api, excel(["Data", "Treino", "Obs"], ["05/01/2027", "Tiros\n6x800", "a\tb\nc"], *[[" "]] * 2500)
    )
    (t,) = r.json()["treinos"]
    assert (t["nome"], t["observacoes"]) == ("Tiros 6x800", "a b\nc")


def test_virgula_decimal_sem_aspas_nao_troca_os_valores_de_coluna(api):
    r = enviar(api, "Data,Treino,Distância,Duração\n05/01/2027,Leve,10,5,50\n").json()
    assert r["treinos"] == [] and "mais colunas" in r["recusadas"][0]["motivo"]


def test_uma_celula_em_uma_linha_absurda_nao_prende_a_leitura(api):
    original = excel(["Data", "Treino"], ["05/01/2027", "x"])
    saida = io.BytesIO()
    with ZipFile(io.BytesIO(original)) as de, ZipFile(saida, "w") as para:
        for nome in de.namelist():
            conteudo = de.read(nome)
            if nome.endswith("sheet1.xml"):
                longe = b'<row r="1000000000000"><c r="A1000000000000"><v>1</v></c></row></sheetData>'
                conteudo = conteudo.replace(b"</sheetData>", longe)
            para.writestr(nome, conteudo)
    assert len(enviar(api, saida.getvalue()).json()["treinos"]) == 1


def test_observacoes_com_muitas_linhas_em_um_csv_com_virgulas(api):
    linhas = "".join('05/01/2027,Leve,"a\nb\nc\nd"\n' for _ in range(700))
    assert len(enviar(api, "Data,Treino,Obs\n" + linhas).json()["treinos"]) == 700


# Importação


def test_importar_de_novo_nao_duplica_e_substituir_troca_so_o_periodo(api):
    lista = [RODAGEM, RODAGEM | {"data": "2027-01-07", "nome": "Tiros"}]
    antes = RODAGEM | {"data": "2027-01-04", "nome": "Fora do período"}
    assert api.post("/api/planilha/treinos", json=antes).status_code == 204
    r = api.post("/api/planilha/importar", json={"treinos": lista})
    esperado = {"primeiro_dia": "2027-01-05", "ultimo_dia": "2027-01-07"}
    assert r.json() == {"importados": 2, "repetidos": 0} | esperado
    r = api.post("/api/planilha/importar", json={"treinos": lista})
    assert r.json() == {"importados": 0, "repetidos": 2} | esperado
    novos = [RODAGEM | {"nome": "A"}, RODAGEM | {"data": "2027-01-07", "nome": "B"}]
    assert api.post("/api/planilha/importar", json={"treinos": novos, "substituir": True}).status_code == 200
    assert [t["nome"] for t in treinos(api)] == ["Fora do período", "A", "B"]


def test_a_importacao_confere_tudo_de_novo_e_nao_grava_pela_metade(api):
    ruim = RODAGEM | {"distancia_m": -1}
    api.post("/api/planilha/treinos", json=RODAGEM)
    r = api.post(
        "/api/planilha/importar", json={"treinos": [RODAGEM | {"nome": "B"}, ruim], "substituir": True}
    )
    assert (r.status_code, list(r.json()["detail"])) == (422, ["distancia"])
    assert [t["nome"] for t in treinos(api)] == ["Rodagem leve"]
    assert api.post("/api/planilha/importar", json={"treinos": []}).status_code == 422


# Cadastro


def test_cria_repete_edita_e_exclui(api):
    assert api.post("/api/planilha/treinos", json=RODAGEM | {"semanas": 3}).status_code == 204
    r = ver(api, "2027-01-20")
    assert (r["total"], r["primeiro_dia"], r["ultimo_dia"]) == (3, "2027-01-05", "2027-01-19")
    assert [d["data"] for d in r["dias"]][::6] == ["2027-01-18", "2027-01-24"]
    t = r["dias"][1]["treinos"][0]
    assert t == RODAGEM | {"data": "2027-01-19", "id": t["id"], "estado": "planejado", "realizado": None}

    rota = f"/api/planilha/treinos/{t['id']}"
    novo = {"data": "2027-01-21", "modalidade": "pedal", "nome": " ", "observacoes": " a \r\n b "}
    assert api.put(rota, json=novo).status_code == 204
    t = treinos(api, "2027-01-20")[0]
    assert (t["data"], t["nome"], t["distancia_m"], t["observacoes"]) == ("2027-01-21", "Pedal", None, "a\nb")
    assert api.delete(rota).status_code == 204
    assert api.delete(rota).status_code == 404
    assert api.put(rota, json=novo).status_code == 404
    assert ver(api)["total"] == 2
    assert api.delete("/api/planilha").status_code == 204
    assert ver(api)["total"] == 0


@pytest.mark.parametrize(
    ("campos", "campo"),
    [
        ({"data": "2025-12-01"}, "data"),
        ({"data": "2030-01-01"}, "data"),
        ({"nome": "x" * 81}, "nome"),
        ({"nome": "a\u0000b"}, "nome"),
        ({"distancia_m": 0}, "distancia"),
        ({"distancia_m": 10**400}, "distancia"),
        ({"duracao_s": 59}, "duracao"),
        ({"duracao_s": 86_401}, "duracao"),
        ({"observacoes": "x" * 1001}, "observacoes"),
        ({"observacoes": "a\u0000b"}, "observacoes"),
        ({"semanas": 0}, "semanas"),
        ({"semanas": 53}, "semanas"),
    ],
)
def test_treino_invalido_explica_o_campo(api, campos, campo):
    r = api.post("/api/planilha/treinos", json=RODAGEM | campos)
    assert (r.status_code, list(r.json()["detail"])) == (422, [campo])
    assert ver(api)["total"] == 0


# O que foi cumprido


def test_feito_exige_a_mesma_modalidade_no_mesmo_dia_e_uma_atividade_por_treino(api, sessao):
    for nome, dia in (
        ("manhã", "05"),
        ("tarde", "05"),
        ("antes", "04"),
        ("hoje", "06"),
        ("amanhã", "07"),
    ):
        api.post("/api/planilha/treinos", json=RODAGEM | {"nome": nome, "data": f"2027-01-{dia}"})
    # Sem dado nenhum, não dá para dizer que o treino não foi feito.
    assert {t["nome"]: t["estado"] for t in treinos(api)}["antes"] == "sem_dados"
    correr(sessao, "2027-01-05", km=9)
    correr(sessao, "2027-01-04", modalidade="pedal")
    estados = {t["nome"]: (t["estado"], (t["realizado"] or {}).get("distancia_m")) for t in treinos(api)}
    assert estados == {
        "antes": ("nao_feito", None),
        "manhã": ("feito", 9000),
        # O último dia com dados ainda pode receber outro treino.
        "tarde": ("sem_dados", None),
        "hoje": ("planejado", None),
        "amanhã": ("planejado", None),
    }


def test_o_sono_chegar_antes_das_atividades_nao_vira_treino_nao_feito(api, sessao):
    api.post("/api/planilha/treinos", json=RODAGEM | {"data": "2027-01-04"})
    sessao.add(Noite(data=HOJE, duracao_s=25_200, origem="garmin"))
    lidas = Progresso(tipo="atividades", de=date(2026, 12, 1), ate=date(2027, 1, 4))
    sessao.add(lidas)
    sessao.flush()

    def estado() -> str:
        return treinos(api)[0]["estado"]

    assert estado() == "sem_dados"
    # A primeira sincronização trouxe o sono e ainda não chegou às atividades.
    lidas.tipo = "sono"
    sessao.flush()
    assert estado() == "sem_dados"
    lidas.tipo = "atividades"
    lidas.ate = HOJE
    sessao.flush()
    assert estado() == "nao_feito"
    # A primeira sincronização ainda não chegou a este dia.
    lidas.de = date(2027, 1, 5)
    sessao.flush()
    assert estado() == "sem_dados"


def test_sem_semana_mostra_a_atual_e_recusa_datas_absurdas(api):
    r = api.get("/api/planilha").json()
    assert (r["hoje"], r["dias"][0]["data"], r["primeiro_dia"]) == ("2027-01-06", "2027-01-04", None)
    for semana in ("0001-01-01", "9999-12-31", "ontem"):
        assert api.get("/api/planilha", params={"semana": semana}).status_code == 422


def test_sem_sessao_nada_responde(visitante):
    assert visitante.get("/api/planilha").status_code == 401
    assert enviar(visitante, "Data;Treino\n").status_code == 401
    assert visitante.delete("/api/planilha").status_code == 401
