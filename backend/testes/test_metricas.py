"""Medidas do arquivo FIT. Todos os números são inventados."""

from datetime import UTC, datetime, timedelta

import pytest
from garmin_falso import arquivo_fit

from app import esquemas
from app.garmin import fit, metricas
from app.garmin.fit import Leitura

RESUMO = {
    "sport": "running",
    "max_heart_rate": 171,
    "avg_cadence": 86,
    "avg_fractional_cadence": 0.5,
    "total_training_effect": 3.4,
    "total_ascent": 0,
    "enhanced_max_speed": 5.0,
    "avg_step_length": 1050.0,
    "avg_vertical_ratio": 8.2,
}


def ler(**opcoes) -> fit.Arquivo:
    return fit.ler(arquivo_fit(**opcoes))


def test_resumo_do_relogio_nas_unidades_do_painel():
    r = metricas.resumo("corrida", ler(sessoes=(RESUMO,)).sessao)
    assert r == {
        "fc_maxima": 171,
        "cadencia_media": 173,
        "efeito_aerobico": 3.4,
        # Plano de verdade: zero medido continua zero.
        "subida_m": 0,
        "velocidade_maxima_kmh": 18.0,
        "passada_mm": 1050,
        "razao_vertical_pct": 8.2,
    }
    # No pedal, a mesma leitura são rotações.
    assert metricas.resumo("pedal", {"avg_cadence": 86}) == {"cadencia_media": 86}


@pytest.mark.parametrize(
    "ruim",
    [
        {"max_heart_rate": 255},
        {"avg_cadence": 0},
        {"total_training_effect": 25.5},
        {"avg_power": 0},
        {"avg_power": "corrompido"},
        {"avg_power": [200, 210]},
        {"enhanced_max_speed": float("nan")},
        {"enhanced_max_speed": 65.0},
    ],
)
def test_valor_impossivel_fica_sem_dado(ruim):
    assert metricas.resumo("corrida", ruim) == {}


def test_campo_antigo_vale_quando_falta_o_novo():
    assert metricas.resumo("pedal", {"max_speed": 10.0}) == {"velocidade_maxima_kmh": 36.0}
    novo_ruim = {"enhanced_max_speed": 900.0, "max_speed": 10.0}
    assert metricas.resumo("pedal", novo_ruim) == {"velocidade_maxima_kmh": 36.0}


def test_arquivo_com_varias_sessoes_ou_nenhuma_fica_sem_resumo():
    assert metricas.colunas("corrida", ler(sessoes=(RESUMO, RESUMO)))["metricas"] is None
    assert metricas.colunas("corrida", ler())["metricas"] is None


def test_toda_medida_lida_chega_na_api():
    assert set(metricas.NOMES) == set(esquemas.Metricas.model_fields)
    assert {"passo_s", *metricas.CURVAS} == set(esquemas.Serie.model_fields)


def test_curvas_com_a_media_de_cada_intervalo():
    a = ler(
        segundos=1400,
        leitura=lambda i: {"heart_rate": 120 if i < 700 else 160, "cadence": 86, "altitude": 700.0},
    )
    s = metricas.serie("corrida", a.leituras)
    assert s["passo_s"] == 15
    assert len(s["fc"]) == 94 <= metricas.PONTOS_DA_SERIE
    assert (s["fc"][0], s["fc"][-1]) == (120, 160)
    assert set(s["cadencia"]) == {172}
    assert set(s["altitude_m"]) == {700}
    # O que o relógio não gravou não vira uma linha em zero.
    assert "potencia" not in s


@pytest.mark.parametrize("segundos", [20, 1199, 1200, 1201, 36_000])
def test_curva_nunca_passa_do_limite_nem_termina_vazia(segundos):
    leituras = [Leitura(float(t), fc=140) for t in range(segundos + 1)]
    fc = metricas.serie("corrida", leituras)["fc"]
    assert len(fc) <= metricas.PONTOS_DA_SERIE
    assert set(fc) == {140}


def test_falta_de_sinal_no_meio_vira_lacuna():
    leituras = [Leitura(float(t), fc=None if 100 <= t < 200 else 140) for t in range(600)]
    assert metricas.serie("corrida", leituras)["fc"][9:21] == [140] + [None] * 10 + [140]


def test_parar_de_pedalar_nao_baixa_a_cadencia_mas_conta_na_potencia():
    leituras = [Leitura(float(t), cadencia=90 * (t % 2), potencia=200 * (t % 2)) for t in range(600)]
    s = metricas.serie("pedal", leituras)
    assert (s["cadencia"][5], s["potencia"][5]) == (90, 100)


def test_treino_sem_leituras_ou_curto_demais_nao_tem_curvas():
    assert metricas.serie("corrida", []) is None
    assert metricas.serie("corrida", [Leitura(0.0, fc=120), Leitura(10.0, fc=120)]) is None
    assert metricas.serie("corrida", ler().leituras) is None


def test_pausa_fica_fora_das_curvas():
    def leitura(_):
        return {"heart_rate": 140}

    sem, com = (ler(leitura=leitura, pausa_s=p).leituras for p in (0, 600))
    assert com[-1].segundo == sem[-1].segundo == 1400
    assert metricas.serie("corrida", com) == metricas.serie("corrida", sem)


def test_registro_feito_durante_a_pausa_e_ignorado():
    comeco = datetime(2026, 12, 28, tzinfo=UTC)

    def em(s):
        return comeco + timedelta(seconds=s)

    eventos = [
        {"event": "timer", "event_type": "stop_all", "timestamp": em(10)},
        {"event": "timer", "event_type": "start", "timestamp": em(20)},
    ]
    registros = [{"timestamp": em(s), "heart_rate": 200 if 10 < s <= 20 else 140} for s in range(31)]
    leituras = fit._leituras(registros, eventos)
    assert {x.fc for x in leituras} == {140}
    assert leituras[-1].segundo == 20


@pytest.mark.parametrize("errado", [0, 100])
def test_salto_na_data_do_relogio_nao_gera_curva_absurda(errado):
    comeco = datetime(2026, 12, 28, tzinfo=UTC)
    registros = [{"timestamp": comeco + timedelta(seconds=s), "heart_rate": 140} for s in range(3600)]
    registros[errado]["timestamp"] += timedelta(days=300 if errado else -300)
    assert fit._leituras(registros, []) == []


# Deriva cardíaca


def ritmo_igual(minutos: int, fc) -> list[Leitura]:
    total = minutos * 60
    return [Leitura(float(t), fc=fc(t / total), velocidade_m_s=3.0, potencia=200) for t in range(total + 1)]


@pytest.mark.parametrize("modalidade", ["corrida", "pedal"])
def test_deriva_mede_quanto_o_rendimento_por_batimento_caiu(modalidade):
    subiu = ritmo_igual(60, lambda parte: 140 if parte <= 0.5 else 147)
    # 1 - 140 / 147
    assert metricas.deriva(modalidade, subiu) == 4.8
    assert metricas.deriva(modalidade, ritmo_igual(60, lambda _: 140)) == 0
    assert metricas.deriva(modalidade, ritmo_igual(60, lambda parte: 147 if parte <= 0.5 else 140)) == -5


def test_deriva_exige_tempo_e_leituras_suficientes():
    assert metricas.deriva("corrida", []) is None
    assert metricas.deriva("corrida", ritmo_igual(39, lambda _: 140)) is None
    assert metricas.deriva("corrida", ritmo_igual(60, lambda parte: 140 if parte > 0.2 else None)) is None
    sem_medidor = [Leitura(float(t), fc=140, velocidade_m_s=8) for t in range(3601)]
    assert metricas.deriva("pedal", sem_medidor) is None
    parado = [Leitura(float(t), fc=140, potencia=0) for t in range(3601)]
    assert metricas.deriva("pedal", parado) is None
