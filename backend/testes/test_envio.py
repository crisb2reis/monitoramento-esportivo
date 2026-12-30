"""Envio de arquivo FIT, só com treinos gerados aqui."""

import tracemalloc
from datetime import UTC, date, datetime, timedelta
from io import BytesIO
from zipfile import ZIP_BZIP2, ZIP_DEFLATED, ZipFile

import pytest
from garmin_falso import ATIVIDADES, CORRIDA, PEDAL, arquivo_fit, pacote, treino_fit
from garmin_falso import corrida as do_garmin
from garmin_fit_sdk import Decoder
from sqlalchemy import func, select
from test_sincronizacao import conta, rodar  # noqa: F401

from app import datas, envio
from app.banco import motor
from app.garmin import fit
from app.gravacao import TRAVA_DAS_ATIVIDADES
from app.modelos import Atividade, Marca, Noite, Usuario, Volta
from app.planilha import atividades_chegaram

ROTA = "/api/atividades/arquivo"


@pytest.fixture(autouse=True)
def no_dia(monkeypatch):
    monkeypatch.setattr(datas, "hoje", lambda: date(2026, 12, 28))
    monkeypatch.setattr(envio, "agora", lambda: datetime(2026, 12, 28, 12, tzinfo=UTC))


def quantas(s, tabela=Atividade) -> int:
    return s.scalar(select(func.count()).select_from(tabela))


def test_corrida_enviada_aparece_na_lista_e_no_detalhe(api, sessao):
    r = api.post(ROTA, content=treino_fit())
    assert r.status_code == 201
    d = api.get(f"/api/atividades/{r.json()['id']}").json()
    assert (d["nome"], d["modalidade"], d["data"]) == ("Trilha inventada", "corrida", "2026-12-28")
    assert (d["km"], d["minutos"], d["fc_media"]) == (4.2, pytest.approx(1400 / 60), 148)
    assert (d["carga"], d["origem"]) == (92.5, "arquivo")
    # 3 m/s: cada quilômetro leva 333 ou 334 segundos, conforme o arredondamento.
    assert len(d["trechos"]) == 4 and set(d["trechos"]) <= {333, 334}
    assert d["zonas_min"][0] == pytest.approx(10 / 60)
    assert len(d["percurso"]) > 100
    assert [x["id"] for x in api.get("/api/atividades").json()["itens"]] == [d["id"]]
    assert (quantas(sessao, Volta), quantas(sessao, Marca)) == (2, 1)
    a = sessao.get(Atividade, d["id"])
    assert (a.inicio, a.desvio_utc_min) == (datetime(2026, 12, 28, 9, tzinfo=UTC), -180)
    # As mesmas medidas da sincronização, com a cadência nas duas pernas.
    assert (d["metricas"]["cadencia_media"], d["voltas"][0]["cadencia_media"]) == (170, 173)
    # As telas abrem só com o treino, sem sono nem HRV.
    for tela in ("hoje", "treino", "evolucao", "calendario", "metas", "comparar", "recordes"):
        assert api.get(f"/api/{tela}").status_code == 200, tela


def test_pedal_dentro_do_zip_sem_os_campos_opcionais(api, sessao):
    r = api.post(ROTA, content=pacote(treino_fit(PEDAL, potencia=180, metros_por_s=8.0), "1_ACTIVITY.FIT"))
    assert r.status_code == 201
    a = sessao.get(Atividade, r.json()["id"])
    assert (a.modalidade, a.nome, a.potencia_media, a.trechos) == ("pedal", "Pedal", 180, [180, 180])
    assert (a.fc_media, a.carga) == (None, None)


@pytest.mark.parametrize(
    ("desvio", "guardado", "dia"),
    # Sem fuso no arquivo, vale o do painel. Perto da meia-noite, o dia é o do lugar do treino.
    [(None, -180, 28), (330, 330, 28), (14 * 60, 840, 28), (-10 * 60, -600, 27), (20 * 60, -180, 28)],
)
def test_o_dia_e_o_do_lugar_do_treino(api, sessao, desvio, guardado, dia):
    r = api.post(ROTA, content=treino_fit(desvio_min=desvio))
    a = sessao.get(Atividade, r.json()["id"])
    assert (a.desvio_utc_min, a.data_local) == (guardado, date(2026, 12, dia))


def varios() -> bytes:
    saida = BytesIO()
    with ZipFile(saida, "w") as z:
        for nome in ("a.fit", "b.fit"):
            z.writestr(nome, treino_fit())
    return saida.getvalue()


def um_bit_trocado() -> bytes:
    arquivo = bytearray(treino_fit())
    arquivo[len(arquivo) // 2] ^= 1
    return bytes(arquivo)


def mentiroso(compressao: int) -> bytes:
    """Um pacote que diz ter 1.000 bytes, mas se expande para 150 MB."""
    saida = BytesIO()
    with ZipFile(saida, "w", compressao) as z:
        z.writestr("a.fit", bytes(150_000_000))
    return saida.getvalue().replace((150_000_000).to_bytes(4, "little"), (1000).to_bytes(4, "little"))


@pytest.mark.parametrize(
    ("conteudo", "codigo", "trecho"),
    [
        (lambda: b"", 422, "Escolha um arquivo"),
        (lambda: b"%PDF-1.7 qualquer coisa", 422, "não é um FIT"),
        (lambda: b"PK\x03\x04 quebrado", 422, "não pôde ser aberto"),
        (lambda: pacote(b"texto", "leia.txt"), 422, "nenhum arquivo FIT"),
        (lambda: pacote(b"texto"), 422, "não é um FIT"),
        (varios, 422, "mais de um treino"),
        (lambda: treino_fit()[:3000], 422, "incompleto ou corrompido"),
        (lambda: treino_fit()[:-2] + b"\0\0", 422, "incompleto ou corrompido"),
        (lambda: treino_fit()[:-5], 422, "incompleto ou corrompido"),
        (lambda: um_bit_trocado(), 422, "incompleto ou corrompido"),
        (lambda: treino_fit(CORRIDA | {"total_timer_time": 4e6}), 422, "incompleto ou corrompido"),
        (lambda: mentiroso(ZIP_DEFLATED), 422, "não pôde ser aberto"),
        (lambda: mentiroso(ZIP_BZIP2), 422, "não pôde ser aberto"),
        (lambda: treino_fit()[:14] + bytes(500), 422, "incompleto ou corrompido"),
        (lambda: treino_fit(tipo="course"), 422, "não é de um treino feito"),
        (lambda: arquivo_fit(sessoes=(CORRIDA, PEDAL)), 422, "resumo de um único treino"),
        (lambda: treino_fit(CORRIDA | {"sport": "swimming"}), 422, "só corrida e pedal"),
        (lambda: treino_fit(CORRIDA | {"total_timer_time": 0.0}), 422, "incompleto ou corrompido"),
        (
            lambda: treino_fit(CORRIDA | {"start_time": datetime(1990, 1, 1, tzinfo=UTC)}),
            422,
            "data do treino",
        ),
        (
            lambda: treino_fit(CORRIDA | {"start_time": datetime(2026, 12, 28, 12, 30, tzinfo=UTC)}),
            422,
            "data do treino",
        ),
        (lambda: bytes(envio.TAMANHO_MAXIMO + 1), 413, "passa de 10 MB"),
        # Pequeno por fora, enorme por dentro.
        (lambda: pacote(bytes(envio.TAMANHO_MAXIMO + 1)), 413, "passa de 10 MB"),
    ],
)
def test_arquivo_recusado_explica_e_nao_muda_nada(api, com_dados, conteudo, codigo, trecho):
    antes = quantas(com_dados), quantas(com_dados, Noite)
    r = api.post(ROTA, content=conteudo())
    assert r.status_code == codigo
    assert trecho in r.json()["detail"]
    assert (quantas(com_dados), quantas(com_dados, Noite)) == antes


def test_o_primeiro_envio_tira_os_dados_ficticios(api, com_dados):
    assert api.post(ROTA, content=treino_fit()).status_code == 201
    assert (quantas(com_dados), quantas(com_dados, Noite)) == (1, 0)
    assert api.get("/api/situacao").json() == {
        "origem": "arquivo",
        "ultimo_dia": "2026-12-28",
        "esporte": None,
    }


def test_o_mesmo_treino_nao_entra_duas_vezes(api, sessao):
    assert api.post(ROTA, content=treino_fit()).status_code == 201
    r = api.post(ROTA, content=pacote(treino_fit()))
    assert (r.status_code, r.json()["detail"]) == (409, "Este treino já está no painel")
    # Outra modalidade na mesma hora é outro treino.
    assert api.post(ROTA, content=treino_fit(PEDAL)).status_code == 201
    assert quantas(sessao) == 2


def test_o_garmin_assume_o_treino_enviado_sem_perder_o_tipo(api, conta, sessao):  # noqa: F811
    id_ = api.post(ROTA, content=treino_fit()).json()["id"]
    api.put(f"/api/atividades/{id_}/tipo", json={"tipo": "intervalado"})
    conta.treinos[:] = [
        do_garmin(77, startTimeGMT="2026-12-28 09:00:20", startTimeLocal="2026-12-28 06:00:20"),
        do_garmin(78, startTimeGMT="2026-12-27 09:00:00", startTimeLocal="2026-12-27 06:00:00"),
    ]
    assert ATIVIDADES in conta.respostas
    assert rodar(sessao) == "sucesso"
    sessao.expire_all()
    a = sessao.get(Atividade, id_)
    assert (a.origem, a.id_origem, a.tipo_manual, a.nome) == (
        "garmin",
        "77",
        "intervalado",
        "Corrida inventada",
    )
    assert quantas(sessao) == 2
    # E o caminho contrário: o que já veio do Garmin não entra de novo por arquivo.
    assert api.post(ROTA, content=treino_fit()).status_code == 409
    assert api.delete(f"/api/atividades/{id_}").status_code == 409


def test_copia_que_entrou_junto_com_a_sincronizacao_sai_na_seguinte(api, conta, sessao):  # noqa: F811
    hora = {"startTimeGMT": "2026-12-28 09:00:00", "startTimeLocal": "2026-12-28 06:00:00"}
    conta.treinos[:] = [do_garmin(77, **hora)]
    rodar(sessao)
    a = sessao.scalars(select(Atividade)).one()
    copia = {c.key: getattr(a, c.key) for c in Atividade.__table__.columns if c.key != "id"}
    sessao.add(Atividade(**copia | {"origem": "arquivo", "id_origem": "x"}))
    sessao.commit()
    assert rodar(sessao) == "sucesso"
    assert sessao.scalars(select(Atividade.origem)).all() == ["garmin"]


def test_treino_enviado_nao_muda_a_fonte_do_que_veio_do_garmin(api, sessao):
    sessao.add(Noite(data=date(2026, 12, 20), origem="garmin", duracao_s=27_000))
    sessao.commit()
    api.post(ROTA, content=treino_fit())
    assert api.get("/api/situacao").json()["origem"] == "garmin"


def test_excluir_so_o_que_foi_enviado(api, com_dados):
    ficticia = api.get("/api/atividades").json()["itens"][0]["id"]
    assert api.delete(f"/api/atividades/{ficticia}").status_code == 409
    id_ = api.post(ROTA, content=treino_fit()).json()["id"]
    assert api.delete(f"/api/atividades/{id_}").status_code == 204
    assert [quantas(com_dados, t) for t in (Atividade, Volta, Marca)] == [0, 0, 0]
    assert api.delete(f"/api/atividades/{id_}").status_code == 404


def test_sem_entrar_nada_e_aceito(visitante, sessao):
    assert visitante.post(ROTA, content=treino_fit()).status_code == 401
    assert visitante.delete("/api/atividades/1").status_code == 401
    assert quantas(sessao) == 0


def test_conta_apagada_durante_a_leitura_nao_recebe_o_treino(api, sessao, monkeypatch):
    ler = envio.ler_arquivo

    def apagar_e_ler(conteudo):
        sessao.query(Usuario).delete()
        return ler(conteudo)

    monkeypatch.setattr(envio, "ler_arquivo", apagar_e_ler)
    assert api.post(ROTA, content=treino_fit()).status_code == 401
    assert quantas(sessao) == 0


def test_nome_do_relogio_sem_caracteres_que_o_banco_recusa(api, sessao):
    r = api.post(ROTA, content=treino_fit(CORRIDA | {"sport_profile_name": "A\x01" + "b" * 200}))
    nome = sessao.get(Atividade, r.json()["id"]).nome
    assert nome == ("A" + "b" * 200)[: envio.NOME_MAXIMO]


def test_o_treino_enviado_entra_na_exportacao_e_nao_nos_registros(api, sessao, caplog):
    with caplog.at_level("INFO"):
        api.post(ROTA, content=treino_fit())
    assert "Trilha" not in caplog.text
    t = api.get("/api/dados").json()["tabelas"]
    assert [x["origem"] for x in t["atividades"]["linhas"]] == ["arquivo"]
    assert len(t["voltas"]["linhas"]) == 2


def test_pacote_mentiroso_nao_enche_a_memoria(api):
    pacotes = mentiroso(ZIP_BZIP2), mentiroso(ZIP_DEFLATED)
    tracemalloc.start()
    for conteudo in pacotes:
        api.post(ROTA, content=conteudo)
    pico = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert pico < 60_000_000


@pytest.mark.parametrize("valor", [float("inf"), float("nan"), 1e300, 2**63, [1, 2], "texto"])
@pytest.mark.parametrize(
    "campo",
    ["sport", "total_timer_time", "total_distance", "avg_heart_rate", "avg_power", "training_load_peak"],
)
def test_valor_absurdo_no_resumo_nunca_vira_erro_do_servidor(api, monkeypatch, campo, valor):
    """O FIT deixa declarar qualquer tipo em um campo. O leitor entrega o valor como veio."""
    ler = Decoder.read

    def com_absurdo(self, *a, **k):
        mensagens, erros = ler(self, *a, **k)
        mensagens["session_mesgs"][0][campo] = valor
        mensagens["lap_mesgs"][0][campo] = valor
        mensagens["record_mesgs"][5]["power"] = valor
        mensagens["time_in_zone_mesgs"][0]["time_in_hr_zone"][3] = valor
        return mensagens, erros

    monkeypatch.setattr(Decoder, "read", com_absurdo)
    r = api.post(ROTA, content=treino_fit())
    assert r.status_code in (201, 422)
    assert r.status_code == 201 or isinstance(r.json()["detail"], str)
    if r.status_code == 201:
        for tela in ("atividades", "treino", "calendario", "recordes"):
            assert api.get(f"/api/{tela}").status_code == 200


def test_muitas_pausas_dao_o_mesmo_tempo_que_a_soma_direta():
    comeco = datetime(2026, 12, 28, 9, tzinfo=UTC)
    em = [comeco + timedelta(seconds=s) for s in range(400)]
    pausas = [(comeco - timedelta(seconds=9), em[4])] + [(em[i], em[i + 7]) for i in range(10, 380, 20)]
    parado = fit._tempo_parado(pausas, comeco)
    for agora in em:
        direto = sum(max(0.0, (min(f, agora) - max(d, comeco)).total_seconds()) for d, f in pausas)
        assert parado(agora) == direto


def presa() -> bool:
    """Se outra conexão ainda não consegue a trava das atividades."""
    with motor.connect() as outra:
        return not outra.scalar(select(func.pg_try_advisory_xact_lock(TRAVA_DAS_ATIVIDADES, 1)))


@pytest.mark.parametrize("quem", ["envio", "exclusão", "sincronização"])
def test_envio_exclusao_e_sincronizacao_gravam_um_de_cada_vez(api, conta, sessao, quem):  # noqa: F811
    # O teste roda em uma transação só, então a trava fica com ele até o fim.
    assert not presa()
    if quem == "envio":
        assert api.post(ROTA, content=treino_fit()).status_code == 201
    elif quem == "exclusão":
        assert api.delete("/api/atividades/1").status_code == 404
    else:
        rodar(sessao)
    assert presa()


def test_falha_ao_juntar_a_fc_da_cinta_nao_e_arquivo_corrompido(api, monkeypatch):
    ler = Decoder.read
    monkeypatch.setattr(Decoder, "read", lambda *a, **k: (ler(*a, **k)[0], [ValueError("fc")]))
    assert api.post(ROTA, content=treino_fit()).status_code == 201


def test_so_com_arquivos_a_planilha_nao_diz_que_um_treino_deixou_de_ser_feito(api, sessao):
    assert atividades_chegaram(sessao)(date(2026, 12, 20)) is False
    sessao.add(Noite(data=date(2026, 12, 28), origem="ficticio", duracao_s=27_000))
    sessao.commit()
    assert atividades_chegaram(sessao)(date(2026, 12, 20)) is True
    api.post(ROTA, content=treino_fit())
    assert atividades_chegaram(sessao)(date(2026, 12, 20)) is False
