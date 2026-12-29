from datetime import UTC, date, datetime

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import IntegrityError

from app.banco import motor
from app.datas import relogio_local
from app.gravacao import gravar
from app.modelos import Atividade, Hrv, Marca, Mes, Meta, Noite, Prova, ResumoDiario, Sincronizacao, Volta

DIA = date(2026, 12, 28)
CORRIDA = {
    "origem": "garmin",
    "id_origem": "1",
    "inicio": datetime(2026, 12, 29, 2, 40, tzinfo=UTC),
    "desvio_utc_min": -180,
    "data_local": DIA,
    "modalidade": "corrida",
    "nome": "Corrida noturna",
    "distancia_m": 10_000,
    "duracao_s": 3000,
    "carga": 70.0,
}


@pytest.mark.parametrize(
    ("tabela", "linha", "campo", "novo"),
    [
        (Atividade, CORRIDA, "carga", 71.5),
        (Noite, {"data": DIA, "origem": "garmin", "duracao_s": 27_000}, "duracao_s", 27_600),
        (Hrv, {"data": DIA, "origem": "garmin", "media_ms": 60}, "media_ms", 61),
        (ResumoDiario, {"data": DIA, "origem": "garmin", "fc_repouso": 50}, "fc_repouso", None),
        (Mes, {"mes": date(2026, 12, 1), "origem": "garmin", "vo2_corrida": 52.0}, "vo2_corrida", 53.0),
    ],
)
def test_gravar_de_novo_atualiza_sem_duplicar(sessao, tabela, linha, campo, novo):
    gravar(sessao, tabela, [linha])
    gravar(sessao, tabela, [linha])
    gravar(sessao, tabela, [linha | {campo: novo}])
    [salvo] = sessao.scalars(select(tabela))
    assert getattr(salvo, campo) == novo


def test_gravar_so_uma_parte_mantem_o_resto(sessao):
    comum = {"data": DIA, "origem": "garmin"}
    gravar(sessao, ResumoDiario, [comum | {"fc_repouso": 50}])
    gravar(sessao, ResumoDiario, [comum | {"body_battery_ao_acordar": 80}])
    [r] = sessao.scalars(select(ResumoDiario))
    assert (r.fc_repouso, r.body_battery_ao_acordar) == (50, 80)
    gravar(sessao, ResumoDiario, [])
    with pytest.raises(ValueError, match="mesmas colunas"):
        gravar(sessao, ResumoDiario, [comum | {"fc_repouso": 51}, comum | {"body_battery_ao_acordar": 81}])


def test_sem_dado_e_diferente_de_zero(api, sessao):
    comum = {"origem": "garmin"}
    gravar(
        sessao, Noite, [comum | {"data": date(2026, 12, d), "duracao_s": v} for d, v in ((26, 0), (27, None))]
    )
    gravar(sessao, Hrv, [comum | {"data": DIA, "media_ms": 60}])
    sono = {d["data"]: d["sono_min"] for d in api.get("/api/hoje").json()["dias"]}
    # Zero registrado, valor vazio e dia sem nenhum registro.
    assert (sono["2026-12-26"], sono["2026-12-27"], sono["2026-12-25"]) == (0, None, None)
    assert api.get("/api/hoje").json()["media_sono_14"] == 0


@pytest.mark.parametrize(
    ("inicio", "desvio", "dia"),
    [
        # 23h40 em São Paulo já é o dia seguinte em UTC.
        (datetime(2026, 12, 29, 2, 40, tzinfo=UTC), -180, date(2026, 12, 28)),
        # 0h10 em Tóquio ainda é o dia anterior em UTC.
        (datetime(2026, 12, 28, 15, 10, tzinfo=UTC), 540, date(2026, 12, 29)),
    ],
)
def test_treino_perto_da_meia_noite_fica_no_dia_local(api, sessao, inicio, desvio, dia):
    linha = CORRIDA | {"inicio": inicio, "desvio_utc_min": desvio, "data_local": dia}
    gravar(sessao, Atividade, [linha])
    gravar(sessao, ResumoDiario, [{"data": date(2026, 12, 30), "origem": "garmin"}])
    [do_dia] = [d["data"] for d in api.get("/api/calendario").json()["dias"] if d["treinos"]]
    assert do_dia == str(dia) == str(relogio_local(inicio, desvio).date())
    with pytest.raises(IntegrityError, match="ck_atividades_data_local"):
        gravar(sessao, Atividade, [linha | {"id_origem": "2", "data_local": inicio.date()}])


def test_excluir_a_atividade_leva_voltas_e_marcas(sessao):
    gravar(sessao, Atividade, [CORRIDA])
    a = sessao.scalars(select(Atividade)).one()
    for _ in range(2):
        gravar(sessao, Volta, [{"atividade_id": a.id, "numero": 1, "distancia_m": 1000, "duracao_s": 300}])
        gravar(sessao, Marca, [{"atividade_id": a.id, "medida": "tempo", "referencia": 5000, "valor": 1500}])
    assert [sessao.scalar(select(func.count()).select_from(t)) for t in (Volta, Marca)] == [1, 1]
    sessao.delete(a)
    sessao.flush()
    assert [sessao.scalar(select(func.count()).select_from(t)) for t in (Volta, Marca)] == [0, 0]


@pytest.mark.parametrize(
    "invalido",
    [
        lambda: Prova(nome="Meia", data=DIA, distancia_m=0, tempo_desejado_s=6000),
        lambda: Meta(ano=2027, medida="noites_de_sono", alvo=200),
        lambda: Meta(ano=2027, medida="distancia_corrida", alvo=-1),
        lambda: Sincronizacao(resultado="sucesso"),
        lambda: Atividade(**CORRIDA | {"zonas_s": [1, 2, 3]}),
        lambda: Atividade(**CORRIDA | {"desvio_utc_min": None}),
    ],
)
def test_banco_recusa_valores_invalidos(sessao, invalido):
    sessao.add(invalido())
    with pytest.raises(IntegrityError):
        sessao.flush()


def test_indices_por_data_e_modalidade(migrado):
    indices = {i["name"]: i["column_names"] for i in inspect(motor).get_indexes("atividades")}
    assert indices["ix_atividades_data"] == ["usuario_id", "data_local", "id"]
    assert indices["ix_atividades_modalidade_data"] == ["usuario_id", "modalidade", "data_local"]


def test_dados_ficticios_dizem_o_que_foi_calculado(com_dados):
    colunas = {t: set(t.__table__.columns.keys()) for t in (Atividade, Noite, Hrv, ResumoDiario, Mes)}
    for tabela, nomes in colunas.items():
        for calculados in com_dados.scalars(select(tabela.calculados).distinct()):
            assert set(calculados) <= nomes
    assert set(com_dados.scalars(select(Mes.calculados)).first()) == {"ritmo_leve_s_km", "potencia_20min"}


def test_migracao_leva_os_dias_para_as_tabelas_novas_e_volta(migrado):
    alembic = Config("alembic.ini")
    colunas = (
        "data, origem, sono_s, pontuacao_sono, sono_inicio, sono_fim, fases::text, "
        "hrv_ms, hrv_faixa_min, hrv_faixa_max, fc_repouso, body_battery_ao_acordar"
    )
    ler = text(f"SELECT {colunas} FROM dias")
    command.downgrade(alembic, "0003")
    try:
        with motor.begin() as c:
            c.execute(text("INSERT INTO usuario (id, nome, senha_hash) VALUES (1, 'x', 'x')"))
            c.execute(
                text(
                    "INSERT INTO dias VALUES ('2026-12-28', 'ficticio', 26640, 84, '2026-12-27 23:02', "
                    "'2026-12-28 06:38', '[{\"fase\": \"leve\"}]', 60, 52, 66, 50, 81)"
                )
            )
            antes = c.execute(ler).one()
        command.upgrade(alembic, "head")
        with motor.connect() as c:
            assert c.scalar(select(Noite.fim)) == datetime(2026, 12, 28, 9, 38, tzinfo=UTC)
            assert c.execute(select(Hrv.media_ms, Hrv.faixa_min, Hrv.faixa_max)).one() == (60, 52, 66)
        command.downgrade(alembic, "0003")
        with motor.connect() as c:
            assert c.execute(ler).one() == antes
    finally:
        with motor.begin() as c:
            c.execute(text("DELETE FROM dias"))
            c.execute(text("DELETE FROM usuario"))
        command.upgrade(alembic, "head")
