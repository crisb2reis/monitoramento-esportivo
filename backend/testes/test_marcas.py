"""Melhores trechos, com treinos inventados de resultado conhecido."""

from datetime import UTC, date, datetime, timedelta

import pytest
from garmin_falso import arquivo_fit
from sqlalchemy import delete, select

from app.garmin import fit, marcas
from app.garmin.fit import Ponto
from app.gravacao import gravar
from app.modelos import Atividade, Marca
from app.rotas import tipos

HOJE = date(2026, 12, 28)


def corrida(*blocos: tuple[int, float]) -> list[Ponto]:
    """Um ponto por segundo. Cada bloco tem segundos e metros por segundo."""
    pontos, s, d = [Ponto(0, 0.0, None, 0)], 0, 0.0
    for segundos, velocidade in blocos:
        for _ in range(segundos):
            s, d = s + 1, d + velocidade
            pontos.append(Ponto(s, d, None, s))
    return pontos


def tempo(pontos: list[Ponto], metros: int) -> int | None:
    return marcas.melhores_tempos(pontos).get(metros)


def test_o_melhor_quilometro_pode_estar_no_meio():
    # 700 m devagar, 1 km a 4 m/s fora das marcas de quilômetro, e o resto devagar.
    pontos = corrida((350, 2), (250, 4), (900, 2))
    assert tempo(pontos, 1000) == 250
    # 5 km não cabem em 3,5 km.
    assert tempo(pontos, 5000) is None


def test_a_distancia_exata_vale():
    assert tempo(corrida((1250, 4)), 5000) == 1250


def test_pontos_espacados_sao_interpolados():
    pontos = [Ponto(t, t * 3.0, None, t) for t in range(0, 2000, 7)]
    assert tempo(pontos, 1000) == 333


def test_pausa_conta_no_tempo_do_trecho():
    sem = fit.ler(arquivo_fit(segundos=400)).pontos
    com = fit.ler(arquivo_fit(segundos=400, pausa_s=600)).pontos
    # Os 100 s antes da pausa mais 1000 m depois dela não cabem sem passar por ela.
    assert tempo(sem, 1000) == 333
    assert tempo(com, 1000) == 333 + 600


def test_salto_do_gps_nao_vira_recorde():
    pontos = corrida((600, 3))
    salto = [Ponto(p.segundo + 600, p.distancia_m + 1800 + 800, None, p.relogio + 600) for p in pontos[1:]]
    assert tempo(pontos + salto, 1000) == 333
    # O relógio parado não esconde o salto que aconteceu na pausa.
    na_pausa = [Ponto(p.segundo + 600, p.distancia_m + 4800, None, p.relogio + 1200) for p in pontos]
    assert tempo(pontos + na_pausa, 1000) == 333
    # Sem salto, mas em velocidade de carro.
    assert tempo(corrida((600, 9)), 1000) is None


@pytest.mark.parametrize(
    "carro", [[(300, 9.0)], [(900, 9.0)], [(60, 11.5), (30, 0.0)] * 10, [(40, 14.0), (150, 7.0)] * 5]
)
def test_quem_esquece_o_relogio_ligado_no_carro_nao_ganha_recorde(carro):
    assert marcas.melhores_tempos(corrida((2400, 3), *carro)) == {}


def test_medidor_travado_nao_vira_recorde():
    assert marcas.melhores_potencias([(t, 1000) for t in range(1300)]) == {}


def test_melhor_potencia():
    serie = [(t, 300 if 100 < t <= 400 else 150) for t in range(2001)]
    assert marcas.melhor_potencia(serie, 300) == 300
    assert marcas.melhor_potencia(serie, 600) == 225
    assert marcas.melhor_potencia(serie, 3600) is None


@pytest.mark.parametrize("ruim", [5000, None, -3])
def test_leitura_ruim_de_potencia_conta_zero(ruim):
    serie = [(t, ruim if t == 50 else 200) for t in range(101)]
    assert marcas.melhor_potencia(serie, 100) == 198
    assert marcas.melhor_potencia(serie, 30) == 200


def test_silencio_do_medidor_nao_estica_o_ultimo_valor():
    serie = [(t, 200) for t in range(61)] + [(660, 900)]
    assert marcas.melhor_potencia(serie, 300) == 40


def test_sem_medidor_nao_ha_marca_de_potencia():
    assert marcas.melhor_potencia([], 5) is None
    assert marcas.melhor_potencia([(t, None) for t in range(100)], 5) is None
    assert marcas.melhor_potencia([(t, 0) for t in range(100)], 5) is None


def test_potencia_no_rolo_sem_distancia():
    comeco = datetime(2026, 12, 28, 9, tzinfo=UTC)
    registros = [{"timestamp": comeco + timedelta(seconds=s), "power": 210} for s in range(61)]
    assert marcas.melhor_potencia(fit._potencias(registros), 60) == 210


def test_so_as_marcas_que_cabem_na_atividade():
    pedal = marcas.melhores("pedal", fit.ler(arquivo_fit(potencia=200, segundos=700)))
    assert {m["referencia"]: m["valor"] for m in pedal} == dict.fromkeys((5, 15, 30, 60, 120, 300, 600), 200)
    assert {m["medida"] for m in pedal} == {"potencia"}


# A tela


def treino(s, dias: int, valores: dict[int, int], modalidade="corrida") -> int:
    a = Atividade(origem="garmin", id_origem=f"{modalidade}{dias}", modalidade=modalidade, nome="Treino")
    a.data_local, a.duracao_s, a.distancia_m = HOJE - timedelta(days=dias), 3600, 12_000
    s.add(a)
    s.flush()
    medida = "tempo" if modalidade == "corrida" else "potencia"
    linhas = [
        {"atividade_id": a.id, "medida": medida, "referencia": r, "valor": v} for r, v in valores.items()
    ]
    gravar(s, Marca, linhas)
    return a.id


def test_recordes_do_ano_com_a_marca_anterior(api, sessao):
    treino(sessao, 0, {})
    treino(sessao, 200, {1000: 300, 5000: 1500})
    antiga = treino(sessao, 100, {1000: 280})
    novo = treino(sessao, 10, {1000: 270, 5000: 1500})
    treino(sessao, 400, {1000: 200})
    km, cinco, dez, _ = api.get("/api/recordes").json()["corrida"]
    assert km["atual"] == {"atividade_id": novo, "data": "2026-12-18", "valor": 270}
    assert (km["anterior"]["atividade_id"], km["recente"]) == (antiga, True)
    # Empatar não é bater o recorde.
    assert (cinco["atual"]["data"], cinco["anterior"], cinco["recente"]) == ("2026-06-11", None, False)
    assert (dez["atual"], dez["anterior"], dez["recente"]) == (None, None, False)

    # Excluir a atividade devolve o recorde à marca que sobra.
    sessao.execute(delete(Atividade).where(Atividade.id == novo))
    km = api.get("/api/recordes").json()["corrida"][0]
    assert (km["atual"]["atividade_id"], km["anterior"]["valor"], km["recente"]) == (antiga, 300, False)


def test_curva_compara_90_dias_com_os_90_anteriores(api, sessao):
    treino(sessao, 0, {}, "pedal")
    treino(sessao, 89, {5: 700}, "pedal")
    treino(sessao, 90, {5: 650, 15: 500}, "pedal")
    treino(sessao, 179, {5: 660}, "pedal")
    treino(sessao, 180, {5: 900}, "pedal")
    cinco, quinze, trinta, *_ = api.get("/api/recordes").json()["potencia"]
    assert (cinco["atual"], cinco["anterior"]) == (700, 660)
    assert (quinze["atual"], quinze["anterior"]) == (None, 500)
    assert (trinta["atual"], trinta["anterior"]) == (None, None)


def test_evolucao_vem_das_atividades(api, com_dados):
    dezembro = api.get("/api/evolucao").json()["meses"][-1]
    de_dezembro = select(Atividade).where(Atividade.data_local >= date(2026, 12, 1))
    leves = [a for a in com_dados.scalars(de_dezembro) if tipos(com_dados)[a.id] == "rodagem_leve"]
    assert len(leves) > 2
    esperado = sum(a.duracao_s for a in leves) / sum(a.distancia_m / 1000 for a in leves)
    assert dezembro["ritmo_leve_s_km"] == round(esperado)
    # Um treino que deixa de ser leve sai da média.
    for a in leves[1:]:
        a.tipo_manual = "intervalado"
    com_dados.flush()
    um = leves[0]
    dezembro = api.get("/api/evolucao").json()["meses"][-1]
    assert dezembro["ritmo_leve_s_km"] == round(um.duracao_s / (um.distancia_m / 1000))


def test_comparar_so_oferece_longoes(api, com_dados):
    r = api.get("/api/comparar").json()
    assert {c["nome"] for c in r["opcoes"]} == {"Longão"}
    leve = com_dados.scalar(select(Atividade.id).where(Atividade.nome == "Rodagem leve").limit(1))
    # Um endereço salvo com outra corrida continua abrindo.
    salvo = api.get("/api/comparar", params={"a": leve, "b": r["b"]["id"]}).json()
    assert salvo["a"]["id"] == leve and leve in {c["id"] for c in salvo["opcoes"]}
    # Com só um lado no endereço, a tela não compara o treino com ele mesmo.
    for lado, outro in (("a", "b"), ("b", "a")):
        for id_ in (r["a"]["id"], r["b"]["id"]):
            par = api.get("/api/comparar", params={lado: id_}).json()
            assert par[lado]["id"] == id_ != par[outro]["id"]
    longoes = com_dados.scalars(select(Atividade).where(Atividade.nome == "Longão")).all()
    longoes[0].tipo_manual = "longao"
    for a in longoes[1:]:
        a.tipo_manual = "rodagem_leve"
    com_dados.flush()
    r = api.get("/api/comparar").json()
    assert (len(r["opcoes"]), r["a"], r["b"]) == (1, None, None)
