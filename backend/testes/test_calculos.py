from datetime import date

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
    c = calculos.carga_diaria([treino(date(2026, 12, 20)), treino(date(2026, 12, 20))], HOJE, 9)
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
