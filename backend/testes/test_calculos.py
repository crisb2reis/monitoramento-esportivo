from datetime import date, timedelta

import pytest

from app import calculos
from app.modelos import Atividade

HOJE = date(2026, 12, 28)


def treino(dia: date, modalidade="corrida", km=10, minutos=50, **extra) -> Atividade:
    campos = {"fc_media": 140, "carga": 70, "zonas_s": [600, 1800, 600, 0, 0]} | extra
    return Atividade(
        id=dia.toordinal(),
        data_local=dia,
        modalidade=modalidade,
        distancia_m=km * 1000,
        duracao_s=minutos * 60,
        **campos,
    )


def test_semanas_vao_de_segunda_a_domingo_e_excluem_a_atual():
    treinos = [
        treino(date(2026, 12, 20)),
        treino(date(2026, 12, 21)),
        treino(date(2026, 12, 27), "pedal"),
        treino(HOJE),
    ]
    a, b = calculos.semanas_completas(treinos, HOJE, 2)
    assert (a["inicio"], a["fim"], a["quantidade"]) == (date(2026, 12, 14), date(2026, 12, 20), 1)
    assert (b["quantidade"], calculos.minutos_da_semana(b)) == (2, 100)


def test_semana_atravessa_a_virada_do_ano():
    [s] = calculos.semanas_completas([treino(date(2027, 1, 2))], date(2027, 1, 4), 1)
    assert (s["inicio"], s["quantidade"]) == (date(2026, 12, 28), 1)


def test_carga_soma_o_dia_e_sai_da_janela_depois_de_7_dias():
    treinos = [treino(date(2026, 12, 20)), treino(date(2026, 12, 20))]
    c = calculos.carga_diaria(treinos, HOJE, 9, inicio=date(2026, 1, 1))
    assert [round(x["curta"], 2) for x in c] == [20] * 7 + [0, 0]
    assert c[-1]["longa"] == pytest.approx(140 / 42)


def test_media_ignora_dias_sem_dado():
    assert calculos.media([10, None, 20]) == 15
    assert calculos.media([None]) is None


@pytest.mark.parametrize(("carga", "nivel"), [(0, 0), (1, 1), (59.9, 1), (60, 2), (99.9, 2), (100, 3)])
def test_nivel_de_carga(carga, nivel):
    assert calculos.nivel_de_carga(carga) == nivel


@pytest.mark.parametrize(
    ("hrv", "posicao"), [(51, "abaixo"), (52, "dentro"), (66, "dentro"), (67, "acima"), (None, None)]
)
def test_posicao_do_hrv(hrv, posicao):
    assert calculos.posicao_do_hrv(hrv, 52, 66) == posicao
    assert calculos.posicao_do_hrv(hrv, None, 66) is None


def test_ritmo_velocidade_e_batimentos():
    a = treino(HOJE)
    assert calculos.ritmo_s_km(a) == 300
    assert calculos.velocidade_kmh(a) == pytest.approx(12)
    assert calculos.batimentos_por_km(a) == 700
    assert calculos.batimentos_por_km(treino(HOJE, fc_media=None)) is None
    assert calculos.ritmo_s_km(treino(HOJE, km=0)) is None


def test_comparacao_sugere_corrida_antiga_de_distancia_parecida():
    corridas = [
        treino(date(2026, 10, 1), km=5),
        treino(date(2026, 10, 8), km=15),
        treino(date(2026, 12, 20), km=16),
        treino(date(2026, 12, 27), km=16),
    ]
    a, b = calculos.par_para_comparar(corridas)
    assert (a.data_local, b.data_local) == (date(2026, 12, 27), date(2026, 10, 8))
    assert calculos.par_para_comparar(corridas[:1]) is None


def test_janela_sem_historico_suficiente_fica_vazia():
    inicio = date(2026, 12, 21)
    c = calculos.carga_diaria([treino(inicio)], HOJE, 3, inicio)
    assert [x["curta"] for x in c] == [None, 10, 0]
    assert [x["longa"] for x in c] == [None] * 3
    no_limite = calculos.carga_diaria([], HOJE, 1, HOJE - timedelta(days=41))
    assert no_limite[0]["longa"] == 0


LEVE = [600, 1800, 600, 0, 0]
FORTE = [600, 1200, 450, 450, 300]
QUASE = [600, 1300, 353, 447, 300]


@pytest.mark.parametrize(
    ("modalidade", "minutos", "zonas", "tipo"),
    [
        ("corrida", 50, LEVE, "rodagem_leve"),
        ("corrida", 50, FORTE, "intervalado"),
        ("corrida", 50, QUASE, "rodagem_leve"),
        ("corrida", 50, None, None),
        ("corrida", 50, [0] * 5, None),
        ("corrida", 90, LEVE, "longao"),
        ("corrida", 90, None, "longao"),
        ("corrida", 95, FORTE, "intervalado"),
        ("pedal", 149, LEVE, "pedal_resistencia"),
        ("pedal", 149, None, "pedal_resistencia"),
        ("pedal", 60, FORTE, "pedal_resistencia"),
        ("pedal", 150, FORTE, "pedal_longo"),
    ],
)
def test_tipo_do_treino_sem_historico(modalidade, minutos, zonas, tipo):
    a = treino(HOJE, modalidade, minutos=minutos, zonas_s=zonas)
    assert calculos.tipos_de_treino([a]) == {a.id: tipo}


def costume(quantos: int, minutos=50, modalidade="corrida", ate=HOJE) -> list[Atividade]:
    return [treino(ate - timedelta(days=i), modalidade, minutos=minutos) for i in range(1, quantos + 1)]


@pytest.mark.parametrize(
    ("anteriores", "minutos", "tipo"),
    [
        (costume(5), 65, "longao"),
        (costume(5), 64, "rodagem_leve"),
        (costume(4), 65, "rodagem_leve"),
        (costume(5, modalidade="pedal"), 65, "rodagem_leve"),
        # O costume é o das seis semanas anteriores.
        (costume(5, ate=HOJE - timedelta(days=37)), 65, "longao"),
        (costume(5, ate=HOJE - timedelta(days=38)), 65, "rodagem_leve"),
        # Um treino muito longo sozinho não muda a mediana.
        (costume(5) + costume(1, 300, ate=HOJE - timedelta(days=10)), 65, "longao"),
    ],
)
def test_longo_em_relacao_ao_costume(anteriores, minutos, tipo):
    a = treino(HOJE, minutos=minutos)
    assert calculos.tipos_de_treino([a, *anteriores])[a.id] == tipo


def test_treinos_do_mesmo_dia_e_os_de_depois_nao_contam():
    a = treino(HOJE, minutos=65)
    no_dia = [treino(HOJE) for _ in range(5)]
    for i, x in enumerate(no_dia):
        x.id = i
    depois = [treino(HOJE + timedelta(days=i)) for i in range(1, 6)]
    assert calculos.tipos_de_treino([*no_dia, *depois, a])[a.id] == "rodagem_leve"


def test_a_escolha_da_pessoa_vale_mais_que_a_regra():
    a = treino(HOJE, minutos=95, tipo_manual="rodagem_leve")
    assert calculos.tipos_de_treino([a]) == {a.id: "rodagem_leve"}


def test_zonas_ritmo_e_velocidade():
    corrida, pedal = treino(HOJE), treino(HOJE, "pedal", km=30, minutos=60)
    assert calculos.minutos_por_zona([corrida, pedal, treino(HOJE, zonas_s=None)]) == [20, 60, 20, 0, 0]
    assert calculos.ritmo_s_km(corrida) == 300
    assert calculos.velocidade_kmh(pedal) == 30
