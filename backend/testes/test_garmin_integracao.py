"""Integração com um Garmin de mentira, neste computador. Todas as respostas são inventadas."""

import random
import time
from contextlib import nullcontext
from datetime import UTC, date, datetime, timedelta

import pytest
from garmin_falso import (
    ARQUIVO,
    ATIVIDADES,
    BATERIA,
    CHAVE,
    DIA,
    HRV,
    RESUMOS,
    SONO,
    VO2,
    arquivo_fit,
    corrida,
    noite,
    pacote,
    rumo_ao_norte,
)
from sqlalchemy import select

from app import cofre
from app.banco import identificar
from app.chave import situacao
from app.datas import hoje
from app.garmin import campos, cliente, conversao, fit, leitura, metricas
from app.garmin.cliente import Garmin, periodos
from app.garmin.erros import (
    ChaveRecusada,
    ConsultaRecusada,
    FormatoInesperado,
    GarminIndisponivel,
    LimiteAtingido,
)
from app.gravacao import gravar
from app.modelos import Atividade, ConexaoGarmin, Hrv, Noite, ResumoDiario, Volta

# Chave, token e falhas


def test_um_token_serve_para_varias_consultas_e_nao_fica_em_disco(falso, monkeypatch, tmp_path):
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    with Garmin(CHAVE) as g:
        g.sono(DIA, DIA)
        g.hrv(DIA, DIA)
    assert falso.trocas == 1
    assert not list(tmp_path.iterdir())


def test_token_perto_de_vencer_e_trocado_antes_da_consulta(falso):
    falso.validade_s = 60
    with Garmin(CHAVE) as g:
        g.sono(DIA, DIA)
    assert falso.trocas == 2
    assert len(falso.pedidos) == 1


def test_token_recusado_no_meio_e_renovado_e_a_consulta_repetida(falso):
    falso.respostas[SONO] = [noite("2026-12-28")]
    with Garmin(CHAVE) as g:
        falso.token_aceito = "outro"
        assert len(g.sono(DIA, DIA)) == 1
    assert falso.trocas == 2


def test_chave_errada_e_chave_cancelada_no_meio(falso, monkeypatch, tmp_path):
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    with pytest.raises(ChaveRecusada) as erro, Garmin("chave-errada"):
        pass
    assert "chave-errada" not in str(erro.value) and "dado-pessoal" not in str(erro.value)
    with pytest.raises(ChaveRecusada), Garmin(CHAVE) as g:
        falso.token_aceito = "outro"
        falso.falhas["token"] = [401]
        g.sono(DIA, DIA)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("codigo", [400, 401, 403, 404])
def test_consulta_recusada_com_chave_boa_nao_culpa_a_chave(falso, codigo):
    falso.respostas[SONO] = []
    falso.falhas[SONO] = [codigo, codigo]
    with Garmin(CHAVE) as g, pytest.raises(ConsultaRecusada) as erro:
        g.sono(DIA, DIA)
    assert str(codigo) in str(erro.value) and "dado-pessoal" not in str(erro.value)


def test_limite_atingido_para_na_hora(falso):
    falso.respostas[SONO] = []
    falso.falhas[SONO] = [429]
    with Garmin(CHAVE) as g, pytest.raises(LimiteAtingido):
        g.sono(DIA, DIA)
    assert len(falso.pedidos) == 1


def test_falha_passageira_e_repetida(falso):
    falso.respostas[SONO] = [noite("2026-12-28")]
    falso.falhas = {"token": [502], SONO: [503, 500]}
    with Garmin(CHAVE) as g:
        assert len(g.sono(DIA, DIA)) == 1
    assert len(falso.pedidos) == 3


def test_garmin_fora_do_ar(falso, monkeypatch):
    falso.respostas[SONO] = []
    falso.falhas[SONO] = [503] * 3
    with Garmin(CHAVE) as g, pytest.raises(GarminIndisponivel):
        g.sono(DIA, DIA)
    monkeypatch.setenv("GARMIN_PERSONAL_API_BASE_URL", "http://127.0.0.1:9")
    with pytest.raises(GarminIndisponivel), Garmin(CHAVE):
        pass


def test_servidor_que_aceita_e_nao_responde(falso, monkeypatch):
    monkeypatch.setattr(cliente, "TEMPO_MAXIMO_S", 0.2)
    falso.respostas[SONO] = lambda _: time.sleep(0.5)
    comeco = time.monotonic()
    with Garmin(CHAVE) as g, pytest.raises(GarminIndisponivel):
        g.sono(DIA, DIA)
    assert time.monotonic() - comeco < 5


def test_resposta_que_nao_e_json_conta_como_falha_passageira(falso):
    falso.respostas[SONO] = b"<html>em manutencao</html>"
    with Garmin(CHAVE) as g, pytest.raises(GarminIndisponivel):
        g.sono(DIA, DIA)


def test_respeita_o_intervalo_entre_os_pedidos(falso, monkeypatch):
    monkeypatch.setattr(cliente, "INTERVALO_S", 0.2)
    comeco = time.monotonic()
    with Garmin(CHAVE) as g:
        g.sono(DIA, DIA)
        g.hrv(DIA, DIA)
    assert time.monotonic() - comeco >= 0.4


@pytest.mark.parametrize("chave", ["", "\u201caspas\u201d", "quebra\nde-linha", "com espaço"])
def test_chave_mal_colada_e_recusada_sem_ser_enviada(falso, chave):
    with pytest.raises(ChaveRecusada), Garmin(chave):
        pass
    assert falso.trocas == 0


def test_formato_desconhecido_nao_mostra_o_valor(falso):
    falso.respostas[SONO] = [noite("2026-12-28", sleepTimeSeconds="valor-pessoal")]
    with Garmin(CHAVE) as g, pytest.raises(FormatoInesperado) as erro:
        leitura.noites(g, DIA, DIA)
    assert "valor-pessoal" not in str(erro.value) and erro.value.__context__ is None


# Períodos e páginas


def test_periodos_cobrem_todos_os_dias_uma_vez():
    partes = list(periodos(date(2026, 1, 1), date(2026, 3, 1), 28))
    dias = [de + timedelta(days=i) for de, ate in partes for i in range((ate - de).days + 1)]
    assert dias == [date(2026, 1, 1) + timedelta(days=i) for i in range(60)]
    assert list(periodos(DIA, DIA, 28)) == [(DIA, DIA)]
    assert list(periodos(DIA, DIA - timedelta(days=1), 28)) == []


def test_consulta_longa_e_dividida(falso):
    falso.respostas[SONO] = lambda pedido: [noite(pedido[1]["startDate"])]
    with Garmin(CHAVE) as g:
        assert len(leitura.noites(g, date(2026, 1, 1), date(2026, 3, 1))) == 3
    assert falso.pedidos[1][1] == {"startDate": "2026-01-29", "endDate": "2026-02-25"}


def test_atividades_em_paginas_sem_repetir(falso):
    # A 50 aparece nas duas páginas, como quando um treino novo chega no meio da consulta.
    paginas = {"0": [corrida(i) for i in range(1, 51)], "50": [corrida(50), corrida(51)]}
    falso.respostas[ATIVIDADES] = lambda pedido: paginas[pedido[1]["start"]]
    with Garmin(CHAVE) as g:
        ids = [a["id_origem"] for a in leitura.atividades(g, DIA, DIA)]
    assert ids == [str(i) for i in range(1, 52)]


def test_servidor_que_repete_a_mesma_pagina_nao_prende_a_consulta(falso):
    falso.respostas[ATIVIDADES] = [corrida(i) for i in range(50)]
    with Garmin(CHAVE) as g:
        assert len(g.atividades(DIA, DIA)) == 50


# Conversão


def test_dados_do_dia_sao_gravados_como_vieram(falso, sessao, api):
    acordou = datetime(2026, 12, 28, 9, 40, tzinfo=UTC)
    leituras = [
        [int((acordou + timedelta(minutes=m)).timestamp() * 1000), "MEASURED", v]
        for m, v in ((-60, 70), (-4, 83), (9, 82))
    ]
    colunas = ("timestamp", "bodyBatteryStatus", "bodyBatteryLevel")
    falso.respostas = {
        SONO: [noite("2026-12-28")],
        HRV: {
            "hrvSummaries": [
                {
                    "calendarDate": "2026-12-28",
                    "lastNightAvg": 61,
                    "baseline": {"lowUpper": 50, "balancedLow": 55, "balancedUpper": 70},
                }
            ]
        },
        RESUMOS: {"data": [{"calendarDate": "2026-12-28", "heartRate": {"restingValue": 48}}]},
        BATERIA: [
            {
                "date": "2026-12-28",
                "bodyBatteryValuesArray": leituras,
                "bodyBatteryValueDescriptorDTOList": [
                    {"bodyBatteryValueDescriptorIndex": i, "bodyBatteryValueDescriptorKey": c}
                    for i, c in enumerate(colunas)
                ],
            }
        ],
    }
    with Garmin(CHAVE) as g:
        noites = leitura.noites(g, DIA, DIA)
        gravar(sessao, Noite, noites)
        gravar(sessao, Hrv, leitura.hrv(g, DIA, DIA))
        gravar(sessao, ResumoDiario, leitura.resumos(g, DIA, DIA, noites))
    n = sessao.scalars(select(Noite)).one()
    assert (n.data, n.duracao_s, n.pontuacao, n.fim, n.desvio_utc_min) == (DIA, 27_000, 81, acordou, -180)
    assert {f["fase"]: f["segundos"] for f in n.fases} == {
        "profundo": 5400,
        "leve": 15_000,
        "rem": 6600,
        "acordado": 0,
    }
    h = sessao.scalars(select(Hrv)).one()
    assert (h.media_ms, h.faixa_min, h.faixa_max) == (61, 55, 70)
    r = sessao.scalars(select(ResumoDiario)).one()
    assert (r.fc_repouso, r.body_battery_ao_acordar, r.origem) == (48, 83, "garmin")

    # A tela Hoje recebe os mesmos números que o Garmin mandou para a noite.
    tela = api.get("/api/hoje").json()
    fases = {f["fase"]: f["minutos"] for f in tela["noite"].pop("fases")}
    assert fases == {"profundo": 90, "leve": 250, "rem": 110, "acordado": 0}
    assert tela["noite"] == {
        "sono_min": 450,
        "pontuacao": 81,
        "hrv": 61,
        "fc_repouso": 48,
        "body_battery": 83,
        "inicio": "23:00",
        "fim": "06:40",
        "fases_em_ordem": False,
    }
    assert (tela["faixa_hrv"], tela["posicao_hrv"]) == ({"minimo": 55, "maximo": 70}, "dentro")


def test_campo_ausente_vira_sem_dado_e_nunca_zero():
    vazia = conversao.noite({"calendarDate": "2026-12-28", "sleepTimeSeconds": 20_000})
    assert vazia["duracao_s"] == 20_000
    assert all(vazia[c] is None for c in ("pontuacao", "inicio", "fim", "desvio_utc_min", "fases"))
    assert conversao.noite({"calendarDate": "2026-12-28", "sleepTimeSeconds": None}) is None
    assert conversao.hrv({"calendarDate": "2026-12-28", "lastNightAvg": None}) is None
    sem_faixa = conversao.hrv({"calendarDate": "2026-12-28", "lastNightAvg": 60, "baseline": None})
    assert sem_faixa["faixa_min"] is None and sem_faixa["faixa_max"] is None
    assert conversao.resumo_diario({"calendarDate": "2026-12-28"})["fc_repouso"] is None
    minima = conversao.atividade(
        {
            "activityId": 1,
            "startTimeLocal": "2026-12-28 07:00:00",
            "duration": 60,
            "activityType": {"typeKey": "running"},
        }
    )
    opcionais = ("distancia_m", "fc_media", "carga", "potencia_media", "zonas_s", "inicio")
    assert all(minima[c] is None for c in opcionais)
    assert minima["nome"] == "Corrida"


def test_valores_negativos_do_garmin_sao_sem_dado():
    assert conversao.inteiro(-1) is None
    assert conversao.inteiro(0) == 0
    assert conversao.atividade(corrida(1, activityTrainingLoad=-1.0))["carga"] is None


def test_horarios_aceitos_em_texto_ou_milissegundos():
    esperado = datetime(2026, 12, 28, 9, 40, tzinfo=UTC)
    formatos = ("2026-12-28T09:40:00.0", "2026-12-28 09:40:00", "2026-12-28T09:40:00Z", 1_798_450_800_000)
    assert [conversao.momento(x) for x in formatos] == [esperado] * 4


def test_noite_fica_no_dia_em_que_a_pessoa_acordou():
    trocada = conversao.noite(noite("2026-12-28", calendarDate="2026-12-27"))
    assert trocada["data"] == DIA


def test_dois_sonos_no_mesmo_dia_ficam_com_o_mais_longo(falso):
    falso.respostas[SONO] = [noite("2026-12-28"), noite("2026-12-28", sleepTimeSeconds=3000)]
    with Garmin(CHAVE) as g:
        assert [n["duracao_s"] for n in leitura.noites(g, DIA, DIA)] == [27_000]


def test_body_battery_longe_da_hora_de_acordar_nao_serve():
    acordou = datetime(2026, 12, 28, 9, 40, tzinfo=UTC)
    longe = [(acordou + timedelta(hours=2), 60)]
    assert conversao.body_battery_ao_acordar(longe, acordou) is None
    assert conversao.body_battery_ao_acordar(longe, None) is None
    assert conversao.leituras_de_body_battery({"bodyBatteryValuesArray": [[1, 2]]}) == []


@pytest.mark.parametrize(
    ("tipo", "esperado"),
    [
        ({"typeKey": "running", "typeId": 1, "parentTypeId": 17}, "corrida"),
        ({"typeKey": "virtual_run", "typeId": 153, "parentTypeId": 1}, "corrida"),
        ({"typeKey": "indoor_cycling", "typeId": 25, "parentTypeId": 2}, "pedal"),
        ({"typeKey": "road_biking"}, "pedal"),
        ({"typeKey": "motorcycling", "typeId": 90, "parentTypeId": 4}, None),
        ({"typeKey": "motorcycling"}, None),
        ({"typeKey": "strength_training", "typeId": 13, "parentTypeId": 29}, None),
        ({}, None),
        (None, None),
    ],
)
def test_modalidade(tipo, esperado):
    assert conversao.modalidade(tipo) == esperado


def test_vo2_por_modalidade():
    dia = {"generic": {"calendarDate": "2026-12-28", "vo2MaxPreciseValue": 52.3}, "cycling": None}
    assert conversao.vo2(dia) == [("corrida", DIA, 52.3)]


# Arquivo da atividade


def test_atividade_com_arquivo_e_gravada_com_voltas(falso, sessao):
    falso.respostas = {ATIVIDADES: [corrida(7)], ARQUIVO: pacote(arquivo_fit())}
    with Garmin(CHAVE) as g:
        [lida] = leitura.atividades(g, DIA, DIA)
        colunas, voltas, marcas = leitura.detalhes(g, lida)
    gravar(sessao, Atividade, [lida | colunas])
    a = sessao.scalars(select(Atividade)).one()
    gravar(sessao, Volta, [v | {"atividade_id": a.id} for v in voltas])
    assert (a.data_local, a.desvio_utc_min, a.distancia_m, a.duracao_s) == (DIA, -180, 10_012, 3001)
    assert a.zonas_s == [100, 200, 300, 400, 500]
    # 1400 s a 3 m/s são 4,2 km: quatro quilômetros completos.
    assert (a.trecho_m, a.trechos) == (1000, [333] * 4)
    assert a.calculados == ["trecho_m", "trechos", "serie", "deriva_pct"]
    assert marcas == [{"medida": "tempo", "referencia": 1000, "valor": 333}]
    salvas = sessao.scalars(select(Volta).order_by(Volta.numero)).all()
    # 86,5 voltas de uma perna são 173 passos.
    assert [(v.numero, v.fc_maxima, v.cadencia_media, v.subida_m) for v in salvas] == [
        (1, 171, 173, 12),
        (2, 171, 173, 12),
    ]


def test_pausa_nao_entra_no_ritmo():
    assert fit.ritmo_por_km(fit.ler(arquivo_fit(pausa_s=600)).pontos) == [333] * 4


def test_zonas_do_arquivo_somam_o_tempo_acima_da_z5():
    assert fit.ler(arquivo_fit()).zonas_s == [10, 20, 30, 40, 55]


def test_potencia_do_pedal_por_trecho():
    curto = fit.ler(arquivo_fit(metros_por_s=10, potencia=200)).pontos
    assert fit.trechos("pedal", curto) == {"trecho_m": 5000, "trechos": [200, 200]}
    longo = fit.ler(arquivo_fit(metros_por_s=30, potencia=0, segundos=2500)).pontos
    assert fit.trechos("pedal", longo) == {"trecho_m": 10_000, "trechos": [0] * 7}
    sem_medidor = fit.ler(arquivo_fit(metros_por_s=10)).pontos
    assert fit.trechos("pedal", sem_medidor) == {"trecho_m": None, "trechos": None}


def test_atividade_sem_distancia_ou_curta_nao_tem_trechos():
    assert fit.trechos("corrida", []) == {"trecho_m": None, "trechos": None}
    assert fit.trechos("corrida", fit.ler(arquivo_fit(segundos=200)).pontos)["trechos"] is None


@pytest.mark.parametrize(
    "conteudo",
    [b"nao e zip", pacote(b"", "leia.txt"), pacote(b"nao e fit"), pacote(b""), pacote(arquivo_fit()[:9])],
)
def test_arquivo_invalido_tem_erro_proprio(conteudo):
    with pytest.raises(fit.ArquivoInvalido):
        fit.ler(fit.abrir_zip(conteudo))


def test_arquivo_cortado_aproveita_o_que_der():
    inteiro = arquivo_fit()
    assert len(fit.ler(inteiro[: len(inteiro) // 2]).pontos) > 100


def registros(*pares: tuple[int, float | None]) -> list[dict]:
    comeco = datetime(2026, 12, 28, 9, tzinfo=UTC)
    return [{"timestamp": comeco + timedelta(seconds=s), "distance": d} for s, d in pares]


def correndo(de: int = 0, extra: float = 0) -> list[tuple[int, float]]:
    return [(s, s * 3.0 + extra) for s in range(de, 1401)]


def ritmos(pares: list[tuple[int, float | None]]) -> list[int]:
    return fit.ritmo_por_km(fit._pontos(registros(*pares), []))


def test_tempo_conta_desde_o_comeco_mesmo_com_a_distancia_atrasada():
    assert ritmos([(s, None) for s in range(300)] + correndo(de=300)) == [333] * 4


def test_comeco_nao_registrado_fica_sem_ritmo():
    assert ritmos(correndo(extra=2500)) == []


@pytest.mark.parametrize("salto", [9000.0, 40_000_000.0])
def test_salto_isolado_do_sensor_e_ignorado(salto):
    pares = correndo()
    pares[500] = (500, salto)
    assert ritmos(pares) == [333] * 4


def test_salto_que_permanece_nao_gera_ritmo_impossivel():
    assert ritmos(correndo()[:500] + correndo(de=500, extra=5000)) == []


def test_percurso_sai_em_graus_e_com_poucos_pontos():
    p = fit.ler(arquivo_fit(posicao=rumo_ao_norte)).percurso
    assert p[0] == (-15.0, -45.0)
    # 1400 s a 3 m/s, no rumo norte. O último ponto é sempre o fim do treino.
    assert p[-1] == (round(-15 + 4200 / 111_320, 5), -45.0)
    assert 500 < len(p) <= fit.PONTOS_DO_PERCURSO + 2
    longo = fit.ler(arquivo_fit(posicao=rumo_ao_norte, segundos=7000)).percurso
    assert len(longo) <= fit.PONTOS_DO_PERCURSO + 2


def percurso_com(falhas: dict[int, dict]) -> list[tuple[float, float]]:
    return fit.ler(arquivo_fit(posicao=lambda i: falhas.get(i, rumo_ao_norte(i)))).percurso


def test_saltos_e_falta_de_sinal_nao_entram_no_percurso():
    longe = {"position_lat": 2**29, "position_long": 2**29}
    zero = {"position_lat": 0, "position_long": 0}
    # O ponto antigo do começo, um salto no meio, um minuto de túnel e zeros no fim
    falhas = dict.fromkeys(range(20), longe) | {500: longe} | dict.fromkeys(range(700, 760), {})
    p = percurso_com(falhas | dict.fromkeys(range(1390, 1401), zero))
    assert {lon for _, lon in p} == {-45.0}
    assert all(-15 <= lat < -14.96 for lat, _ in p)
    assert [lat for lat, _ in p] == sorted(lat for lat, _ in p)


def test_muitos_saltos_nao_apagam_o_percurso_inteiro():
    longe = {"position_lat": 2**29, "position_long": 2**29}
    p = percurso_com(dict.fromkeys(range(30, 1400, 30), longe))
    assert len(p) > 500
    assert {lon for _, lon in p} == {-45.0}


def test_sem_gps_ou_parado_nao_ha_percurso():
    assert fit.ler(arquivo_fit()).percurso == []
    assert fit.ler(arquivo_fit(posicao=lambda _: rumo_ao_norte(0))).percurso == []


def test_arquivos_corrompidos_so_dao_o_erro_proprio():
    sorteio = random.Random(4)
    for original, abrir in (
        (pacote(arquivo_fit()), fit.abrir_zip),
        (arquivo_fit(segundos=60, posicao=rumo_ao_norte), fit.ler),
    ):
        for _ in range(300):
            estragado = bytearray(original)
            for _ in range(5):
                estragado[sorteio.randrange(len(estragado))] = sorteio.randrange(256)
            try:
                lido = abrir(bytes(estragado))
                if isinstance(lido, fit.Arquivo):
                    fit.trechos("corrida", lido.pontos)
                    fit.trechos("pedal", lido.pontos)
                    for modalidade in ("corrida", "pedal"):
                        metricas.colunas(modalidade, lido)
                        metricas.voltas(modalidade, lido)
            except fit.ArquivoInvalido:
                pass


def test_zona_faltando_deixa_as_cinco_sem_dado_e_o_arquivo_completa(falso):
    falso.respostas = {ATIVIDADES: [corrida(7, hrTimeInZone_3=None)], ARQUIVO: pacote(arquivo_fit())}
    with Garmin(CHAVE) as g:
        [lida] = leitura.atividades(g, DIA, DIA)
        assert lida["zonas_s"] is None
        assert leitura.detalhes(g, lida)[0]["zonas_s"] == [10, 20, 30, 40, 55]


# Comando que confere os campos


@pytest.fixture
def cadastrar(sessao, cofre_aberto, monkeypatch):
    """O comando abre a própria sessão. Aqui ela usa a do teste, que é desfeita no final."""
    monkeypatch.setattr(campos, "Session", lambda _: nullcontext(sessao))
    monkeypatch.setattr(campos, "dia_de_hoje", lambda: DIA)

    def guardar(chave: str) -> None:
        identificar(sessao, 1)  # O comando, sem achar uma chave, deixa a sessão sem conta.
        sessao.merge(ConexaoGarmin(usuario_id=1, chave_cifrada=cofre.cifrar(chave), vence_em=hoje()))
        sessao.commit()

    return guardar


def test_relatorio_nao_chama_de_ausente_o_que_nao_conseguiu_consultar(falso, cadastrar, capsys):
    cadastrar(CHAVE)
    falso.respostas = {
        SONO: [noite("2026-12-28", sleepEndTimestampGMT="valor-pessoal")],
        HRV: {},
        RESUMOS: {"data": [{"calendarDate": "2026-12-28", "heartRate": {"restingValue": 48}}]},
    }
    falso.falhas[HRV] = [503] * 3
    assert campos.principal() == 0
    saida, erros = capsys.readouterr()
    assert "Sono: falhou: o Garmin respondeu em um formato que o painel não conhece" in saida
    assert "HRV: falhou: o Garmin está fora do ar" in saida
    assert "Sono: duração" not in saida and "HRV: média" not in saida
    assert "FC de repouso: encontrado" in saida
    assert "Body Battery ao acordar: não conferido" in saida
    assert "valor-pessoal" not in saida + erros


def test_relatorio_de_campos_nao_mostra_valores(falso, cadastrar, capsys):
    cadastrar(CHAVE)
    falso.respostas = {
        SONO: [noite("2026-12-27", sleepScores=None), noite("2026-12-28")],
        HRV: {
            "hrvSummaries": [
                {"calendarDate": "2026-12-27"},
                {"calendarDate": "2026-12-28", "lastNightAvg": 61},
            ]
        },
        RESUMOS: {
            "data": [
                {"calendarDate": "2026-12-27"},
                {"calendarDate": "2026-12-28", "heartRate": {"restingValue": 48}},
            ]
        },
        ATIVIDADES: [corrida(7)],
        ARQUIVO: pacote(
            arquivo_fit(
                posicao=rumo_ao_norte,
                leitura=lambda _: {"heart_rate": 143},
                sessoes=({"total_training_effect": 3.7},),
            )
        ),
        VO2: [],
    }
    falso.falhas[VO2] = [403]
    assert campos.principal() == 0
    saida = capsys.readouterr().out
    for linha in (
        "Sono: duração: encontrado",
        "Sono: pontuação: parcial",
        "HRV: média da noite: parcial",
        "HRV: faixa pessoal: ausente",
        "FC de repouso: parcial",
        "Body Battery ao acordar: ausente",
        "VO2 máx.: falhou: o Garmin não aceitou esta consulta (código 403)",
        "Corrida: ritmo por km da última atividade: encontrado",
        "Corrida: percurso da última atividade: encontrado",
        "Corrida: efeito_aerobico da última atividade: encontrado",
        "Corrida: tss da última atividade: ausente",
        "Corrida: curva de fc da última atividade: encontrado",
        "Corrida: curva de potencia da última atividade: ausente",
        "Pedal: sem atividade nos últimos 28 dias",
        "Histórico de atividades, um ano atrás: encontrado",
    ):
        assert linha in saida
    for valor in (
        "27000",
        "81",
        "61",
        "48",
        "Corrida inventada",
        "148",
        "143",
        "3.7",
        "92",
        "-45.0",
        "dado-pessoal",
        CHAVE,
    ):
        assert valor not in saida


def test_relatorio_sem_chave_com_chave_errada_e_no_limite(falso, cadastrar, sessao, capsys):
    assert campos.principal() == 0
    assert "Garmin desconectado" in capsys.readouterr().out
    cadastrar("chave-errada")
    assert campos.principal() == 1
    assert "recusou a chave" in capsys.readouterr().err
    assert situacao(sessao).estado == "recusada"
    cadastrar(CHAVE)
    falso.respostas[SONO] = []
    falso.falhas[SONO] = [429]
    assert campos.principal() == 1
    assert "reduzir o ritmo" in capsys.readouterr().err
    # O limite não é culpa da chave, e a troca que deu certo tira o aviso antigo.
    assert situacao(sessao).estado == "ultimos_dias"
