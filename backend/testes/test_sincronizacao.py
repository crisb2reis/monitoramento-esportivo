"""Sincronização completa, com o Garmin de mentira e um PostgreSQL de verdade."""

import re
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
from pydantic import SecretStr
from sqlalchemy import func, select, text, update

from app import cofre, datas, sincronizacao
from app.config import config
from app.garmin import sincronizar
from app.modelos import (
    Atividade,
    ConexaoGarmin,
    Hrv,
    Marca,
    Mes,
    Noite,
    Progresso,
    ResumoDiario,
    Sincronizacao,
    Volta,
)

ALVO = DIA - timedelta(days=sincronizar.HISTORICO)
TABELAS = (Noite, Hrv, ResumoDiario, Mes, Atividade, Volta)


def dias(pedido) -> list[date]:
    """Os dias pedidos, tanto nos parâmetros como no caminho."""
    caminho, p = pedido
    de, ate = (
        (p["startDate"], p["endDate"]) if "startDate" in p else re.findall(r"\d{4}-\d\d-\d\d", caminho)[-2:]
    )
    inicio = date.fromisoformat(de)
    return [inicio + timedelta(days=i) for i in range((date.fromisoformat(ate) - inicio).days + 1)]


def todo_dia(linha):
    return lambda pedido: [linha(str(d)) for d in dias(pedido) if ALVO <= d <= DIA]


def leituras(dia: str) -> dict:
    acordou = datetime.fromisoformat(f"{dia}T09:40:00+00:00")
    nomes = ("timestamp", "bodyBatteryLevel")
    return {
        "date": dia,
        "bodyBatteryValuesArray": [[int(acordou.timestamp() * 1000), 80]],
        "bodyBatteryValueDescriptorDTOList": [
            {"bodyBatteryValueDescriptorIndex": i, "bodyBatteryValueDescriptorKey": n}
            for i, n in enumerate(nomes)
        ],
    }


@pytest.fixture
def conta(falso, sessao, cofre_aberto, monkeypatch):
    """Um ano de dados inventados e a chave cadastrada."""
    monkeypatch.setattr(datas, "hoje", lambda: DIA)
    treinos = [
        corrida(1),
        corrida(2, startTimeGMT="2026-08-01 10:00:00", startTimeLocal="2026-08-01 07:00:00"),
    ]
    falso.respostas = {
        SONO: todo_dia(noite),
        HRV: lambda p: {"hrvSummaries": todo_dia(lambda d: {"calendarDate": d, "lastNightAvg": 60})(p)},
        RESUMOS: lambda p: {
            "data": todo_dia(lambda d: {"calendarDate": d, "heartRate": {"restingValue": 48}})(p)
        },
        BATERIA: todo_dia(leituras),
        VO2: todo_dia(lambda d: {"generic": {"calendarDate": d, "vo2MaxPreciseValue": 40 + int(d[8:]) / 10}}),
        ATIVIDADES: lambda p: [t for t in treinos if date.fromisoformat(t["startTimeLocal"][:10]) in dias(p)],
        ARQUIVO: pacote(arquivo_fit(posicao=rumo_ao_norte, sessoes=({"total_ascent": 55},))),
    }
    falso.treinos = treinos
    sessao.add(
        ConexaoGarmin(usuario_id=1, chave_cifrada=cofre.cifrar(CHAVE), vence_em=DIA, cadastrada_em=agora())
    )
    sessao.commit()
    return falso


def agora() -> datetime:
    return datetime.now(UTC)


def quantos(sessao, tabela) -> int:
    return sessao.scalar(select(func.count()).select_from(tabela))


def ultima(sessao) -> Sincronizacao:
    return sessao.scalars(select(Sincronizacao).order_by(Sincronizacao.id.desc())).first()


def rodar(sessao) -> str:
    return sincronizar.sincronizar(sessao, CHAVE)


def test_carga_inicial_traz_um_ano_e_troca_os_dados_ficticios(conta, com_dados):
    assert rodar(com_dados) == "sucesso"
    assert [quantos(com_dados, t) for t in TABELAS] == [366, 366, 366, 13, 2, 4]
    for tabela in TABELAS[:-1]:
        assert set(com_dados.scalars(select(tabela.origem))) == {"garmin"}
    r = com_dados.get(ResumoDiario, (1, ALVO))
    assert (r.fc_repouso, r.body_battery_ao_acordar) == (48, 80)
    # O último valor do mês, e não o último a ser consultado.
    assert com_dados.get(Mes, (1, date(2026, 8, 1))).vo2_corrida == pytest.approx(43.1)
    assert com_dados.get(Mes, (1, date(2026, 12, 1))).vo2_corrida == pytest.approx(42.8)
    assert {p.de for p in com_dados.scalars(select(Progresso))} == {ALVO}
    feita = ultima(com_dados)
    assert (feita.resultado, feita.mensagem, feita.itens > 1000) == ("sucesso", None, True)


def test_repetir_nao_duplica_e_reconsulta_so_os_ultimos_7_dias(conta, sessao):
    rodar(sessao)
    antes = [quantos(sessao, t) for t in TABELAS]
    conta.pedidos.clear()
    assert rodar(sessao) == "sucesso"
    assert [quantos(sessao, t) for t in TABELAS] == antes
    assert [len(dias(p)) for p in conta.pedidos if p[0].startswith(SONO)] == [7]
    # O arquivo de cada atividade só é baixado uma vez.
    assert not [p for p in conta.pedidos if p[0].startswith(ARQUIVO)]


def test_carga_interrompida_continua_de_onde_parou(conta, sessao):
    rodar_ate = 5
    vistos = []

    class Caiu(BaseException):
        pass

    def sono(s, g, de, ate):
        if len(vistos) == rodar_ate:
            raise Caiu
        vistos.append(de)
        return sincronizar.sono(s, g, de, ate)

    tipos = sincronizar.TIPOS | {"sono": ("Sono", sono)}
    with pytest.MonkeyPatch.context() as m:
        m.setattr(sincronizar, "TIPOS", tipos)
        with pytest.raises(Caiu):
            rodar(sessao)
    sessao.rollback()
    parou_em = sessao.get(Progresso, (1, "sono")).de
    assert parou_em == vistos[-1] and parou_em > ALVO
    assert ultima(sessao).resultado is None
    conta.pedidos.clear()
    assert rodar(sessao) == "sucesso"
    pedidos = [dias(p) for p in conta.pedidos if p[0].startswith(SONO)]
    assert pedidos[1][-1] == parou_em - timedelta(days=1)
    assert quantos(sessao, Noite) == 366


def test_depois_de_dias_parado_nao_fica_buraco(conta, sessao, monkeypatch):
    rodar(sessao)
    monkeypatch.setattr(datas, "hoje", lambda: DIA + timedelta(days=40))
    conta.pedidos.clear()
    rodar(sessao)
    pedidos = [d for p in conta.pedidos if p[0].startswith(SONO) for d in dias(p)]
    assert min(pedidos) == DIA - timedelta(days=6) and max(pedidos) == DIA + timedelta(days=40)


def test_falha_em_um_tipo_nao_impede_os_outros(conta, sessao):
    conta.falhas[HRV] = [403]
    assert rodar(sessao) == "parcial"
    assert quantos(sessao, Hrv) == 0
    assert quantos(sessao, Noite) == 366
    assert ultima(sessao).mensagem == "HRV: o Garmin não aceitou esta consulta (código 403)"
    assert rodar(sessao) == "sucesso"
    assert quantos(sessao, Hrv) == 366


def test_body_battery_espera_o_sono_que_falhou(conta, sessao):
    conta.falhas[SONO] = [403]
    assert rodar(sessao) == "parcial"
    assert sessao.get(Progresso, (1, "body_battery")) is None
    assert rodar(sessao) == "sucesso"
    assert sessao.get(ResumoDiario, (1, ALVO)).body_battery_ao_acordar == 80


def test_historico_que_o_garmin_nao_oferece_so_e_aceito_na_terceira_recusa(conta, sessao):
    original = conta.respostas[SONO]
    antigo = date(2026, 10, 1)
    conta.respostas[SONO] = lambda pedido: 400 if dias(pedido)[0] < antigo else original(pedido)
    assert [rodar(sessao) for _ in range(4)] == ["parcial", "parcial", "sucesso", "sucesso"]
    # Mostra o que veio de verdade, com a precisão de uma semana.
    ate_onde = sessao.get(Progresso, (1, "sono")).de
    assert antigo <= ate_onde < antigo + timedelta(days=7)
    assert sincronizacao.situacao(sessao).historico_desde == ate_onde
    assert quantos(sessao, Noite) == (DIA - ate_onde).days + 1


def test_uma_recusa_passageira_nao_descarta_o_historico(conta, sessao):
    original, recusar = conta.respostas[SONO], [False, True, True]
    conta.respostas[SONO] = lambda p: 400 if recusar and recusar.pop(0) else original(p)
    assert rodar(sessao) == "parcial"
    assert "dias mais antigos" in ultima(sessao).mensagem
    assert rodar(sessao) == "sucesso"
    assert quantos(sessao, Noite) == 366


def test_dado_que_a_conta_nao_tem_nao_e_falha(conta, sessao):
    conta.respostas[VO2] = 404
    assert rodar(sessao) == "sucesso"
    assert quantos(sessao, Mes) == 0


def test_registro_estranho_fica_de_fora_sem_apagar_o_que_ja_existe(conta, sessao):
    conta.treinos.append(corrida(3, startTimeGMT="2026-12-26 10:00:00", startTimeLocal="2026-12-26 07:00:00"))
    rodar(sessao)
    conta.treinos[2]["duration"] = "valor-pessoal"
    assert rodar(sessao) == "parcial"
    assert "Atividades: alguns registros" in ultima(sessao).mensagem
    assert quantos(sessao, Atividade) == 3


@pytest.mark.parametrize(
    ("falhas", "trecho"),
    [
        ({HRV: [429]}, "reduzir o ritmo"),
        ({HRV: [503] * 3, RESUMOS: [503] * 3}, "fora do ar"),
    ],
)
def test_limite_ou_garmin_fora_do_ar_para_e_guarda_o_que_ja_veio(conta, sessao, falhas, trecho):
    conta.falhas = falhas
    assert rodar(sessao) == "parcial"
    assert trecho in ultima(sessao).mensagem
    assert quantos(sessao, Noite) == 28
    assert not [p for p in conta.pedidos if p[0].startswith(ATIVIDADES)]


def test_chave_recusada_marca_a_conexao_e_para_as_automaticas(conta, sessao):
    conta.falhas["token"] = [401]
    assert rodar(sessao) == "falha"
    assert "recusou a chave" in ultima(sessao).mensagem
    assert not sincronizar.esta_na_hora(sessao)
    sessao.get(ConexaoGarmin, 1).pedida_em = agora()
    assert sincronizar.esta_na_hora(sessao)


def test_erro_inesperado_fica_registrado_sem_o_texto(conta, sessao, monkeypatch, caplog):
    def quebrar(*_):
        raise RuntimeError("valor-pessoal")

    monkeypatch.setattr(sincronizar, "TIPOS", {"sono": ("Sono", quebrar)})
    assert rodar(sessao) == "falha"
    assert ultima(sessao).mensagem == "o painel teve um erro inesperado"
    assert "RuntimeError" in caplog.text and "valor-pessoal" not in caplog.text


@pytest.mark.parametrize("troca", [False, True])
def test_quem_desconecta_no_meio_nao_recebe_mais_dados(conta, sessao, troca):
    def mudar_a_chave(s, g, de, ate):
        c = s.get(ConexaoGarmin, 1)
        if troca:
            c.cadastrada_em = agora()
        else:
            s.delete(c)
        s.commit()
        return sincronizar.hrv(s, g, de, ate)

    with pytest.MonkeyPatch.context() as m:
        m.setattr(sincronizar, "TIPOS", sincronizar.TIPOS | {"hrv": ("HRV", mudar_a_chave)})
        assert rodar(sessao) == "parcial"
    assert quantos(sessao, Hrv) == 0
    assert "mudou" in ultima(sessao).mensagem


def test_atividade_corrigida_apagada_e_sem_distancia(conta, sessao):
    conta.treinos.append(
        corrida(3, distance=None, startTimeGMT="2026-12-26 10:00:00", startTimeLocal="2026-12-26 07:00:00")
    )
    conta.treinos.append(corrida(4, startTimeGMT="2026-12-25 10:00:00", startTimeLocal="2026-12-25 07:00:00"))
    rodar(sessao)
    por_id = {a.id_origem: a for a in sessao.scalars(select(Atividade))}
    assert por_id["3"].distancia_m is None and len(por_id) == 4
    # A 1 foi corrigida e perdeu as zonas do resumo; a 4 foi apagada no Garmin.
    conta.treinos[0] |= {"distance": 9000.0, "hrTimeInZone_1": None}
    del conta.treinos[3]
    conta.pedidos.clear()
    rodar(sessao)
    sessao.expire_all()
    assert {a.id_origem for a in sessao.scalars(select(Atividade))} == {"1", "2", "3"}
    assert (por_id["1"].distancia_m, por_id["1"].zonas_s) == (9000, [10, 20, 30, 40, 55])
    assert [p[0] for p in conta.pedidos if p[0].startswith(ARQUIVO)] == [f"{ARQUIVO}/1"]


def test_tipo_corrigido_pela_pessoa_sobrevive_a_sincronizacao(conta, sessao):
    rodar(sessao)
    a = sessao.scalars(select(Atividade).where(Atividade.id_origem == "1")).one()
    a.tipo_manual = "longao"
    sessao.commit()
    # Mesmo que a atividade tenha mudado no Garmin.
    conta.treinos[0]["distance"] = 9000.0
    rodar(sessao)
    sessao.expire_all()
    assert (a.distancia_m, a.tipo_manual) == (9000, "longao")


def test_trocar_o_esporte_no_garmin_desfaz_o_tipo_corrigido(conta, sessao):
    rodar(sessao)
    a = sessao.scalars(select(Atividade).where(Atividade.id_origem == "1")).one()
    a.tipo_manual = "longao"
    sessao.commit()
    conta.treinos[0]["activityType"] = {"typeKey": "cycling"}
    assert rodar(sessao) == "sucesso"
    sessao.expire_all()
    assert (a.modalidade, a.tipo_manual) == ("pedal", None)
    # O arquivo é lido de novo: rotações no lugar de passos, e nenhum ritmo por km em um pedal.
    voltas = select(Volta.cadencia_media).where(Volta.atividade_id == a.id)
    assert (set(sessao.scalars(voltas)), a.trechos) == ({86}, None)


def test_medias_esperam_as_atividades_antigas(api, conta, sessao):
    rodar(sessao)
    assert api.get("/api/treino").json()["media_anterior_min"] is not None
    p = sessao.get(Progresso, (1, "atividades"))
    p.de = DIA - timedelta(days=10)
    sessao.commit()
    r = api.get("/api/treino").json()
    assert r["media_anterior_min"] is None and r["carga"][-1]["longa"] is None
    assert r["carga"][-1]["curta"] is not None
    # Nenhuma busca de atividades deu certo ainda.
    sessao.delete(p)
    sessao.commit()
    assert api.get("/api/treino").json()["carga"][-1]["curta"] is None


def test_lista_vazia_do_garmin_nao_apaga_as_atividades(conta, sessao):
    rodar(sessao)
    conta.treinos.clear()
    rodar(sessao)
    assert quantos(sessao, Atividade) == 2


@pytest.mark.parametrize("resposta", [404, b"", b"nao e zip"])
def test_atividade_sem_arquivo_nao_e_pedida_de_novo(conta, sessao, resposta):
    conta.respostas[ARQUIVO] = resposta
    assert rodar(sessao) == "sucesso"
    assert quantos(sessao, Volta) == 0
    conta.pedidos.clear()
    rodar(sessao)
    assert not [p for p in conta.pedidos if p[0].startswith(ARQUIVO)]


def test_arquivo_que_sumiu_do_garmin_nao_apaga_o_que_ja_foi_lido(conta, sessao):
    rodar(sessao)
    antes = [quantos(sessao, t) for t in (Volta, Marca)]
    assert min(antes) > 0
    sessao.execute(update(Atividade).values(arquivo_lido_em=None))
    sessao.commit()
    conta.respostas[ARQUIVO] = 404
    assert rodar(sessao) == "sucesso"
    assert [quantos(sessao, t) for t in (Volta, Marca)] == antes
    assert None not in sessao.scalars(select(Atividade.trechos)).all()
    assert None not in sessao.scalars(select(Atividade.percurso)).all()
    assert all(m == {"subida_m": 55} for m in sessao.scalars(select(Atividade.metricas)))


def test_arquivo_novo_sem_gps_nem_resumo_tira_os_antigos(conta, sessao):
    rodar(sessao)
    assert sessao.scalars(select(Atividade.percurso)).first()[0] == [-15.0, -45.0]
    sessao.execute(update(Atividade).values(arquivo_lido_em=None))
    sessao.commit()
    conta.respostas[ARQUIVO] = pacote(arquivo_fit())
    rodar(sessao)
    assert set(sessao.scalars(select(Atividade.percurso))) == {None}
    assert set(sessao.scalars(select(Atividade.metricas))) == {None}


@pytest.mark.parametrize("codigo", [403, 503])
def test_arquivos_ruins_nao_travam_os_bons_nem_o_historico(conta, sessao, codigo):
    novas = {"startTimeGMT": "2026-12-26 10:00:00", "startTimeLocal": "2026-12-26 07:00:00"}
    conta.treinos += [corrida(n, **novas) for n in (11, 12, 13)]
    bom = conta.respostas[ARQUIVO]
    ruins = {f"{ARQUIVO}/{n}" for n in (1, 11, 12, 13)}
    conta.respostas[ARQUIVO] = lambda p: codigo if p[0] in ruins else bom
    assert rodar(sessao) == "parcial"
    assert "Detalhes das atividades" in ultima(sessao).mensagem
    assert quantos(sessao, Noite) == 366
    rodar(sessao)
    # A atividade antiga tinha arquivo bom, e a fila chegou até ela.
    assert set(sessao.scalars(select(Atividade.id_origem).join(Volta))) == {"2"}
    for _ in range(8):
        resultado = rodar(sessao)
    # Recusa repetida é definitiva. Queda do Garmin não: quando ele volta, nada se perdeu.
    assert resultado == ("sucesso" if codigo == 403 else "parcial")
    if codigo == 503:
        ruins.clear()
        assert rodar(sessao) == "sucesso"
        assert len(set(sessao.scalars(select(Volta.atividade_id)))) == 5


def test_arquivo_que_o_banco_recusa_nao_trava_os_outros(conta, sessao, monkeypatch):
    original = sincronizar.leitura.detalhes

    def estranho(g, a):
        colunas, voltas, marcas = original(g, a)
        if a["id_origem"] == "1":
            voltas = [v | {"duracao_s": 10**12} for v in voltas]
        return colunas, voltas, marcas

    monkeypatch.setattr(sincronizar.leitura, "detalhes", estranho)
    assert rodar(sessao) == "parcial"
    assert "não conseguiu guardar" in ultima(sessao).mensagem
    assert set(sessao.scalars(select(Atividade.id_origem).join(Volta))) == {"2"}


# Quando sincronizar


def test_hora_de_sincronizar(conta, sessao):
    assert sincronizar.esta_na_hora(sessao)
    rodar(sessao)
    assert not sincronizar.esta_na_hora(sessao)
    feita = ultima(sessao)
    feita.iniciada_em -= timedelta(minutes=61)
    sessao.get(ConexaoGarmin, 1).cadastrada_em -= timedelta(hours=2)
    assert sincronizar.esta_na_hora(sessao)
    feita.iniciada_em = agora()
    assert not sincronizar.esta_na_hora(sessao)
    sessao.get(ConexaoGarmin, 1).cadastrada_em = agora()
    assert sincronizar.esta_na_hora(sessao)
    sessao.delete(sessao.get(ConexaoGarmin, 1))
    sessao.flush()
    assert not sincronizar.esta_na_hora(sessao)


def test_duas_nao_rodam_ao_mesmo_tempo(conta, sessao):
    assert not sincronizacao.em_andamento(sessao)
    with sincronizar.com_a_trava(1) as minha:
        assert minha and sincronizacao.em_andamento(sessao)
        assert sincronizar.verificar(sessao, agora=True) is None
    assert not conta.pedidos and not sincronizacao.em_andamento(sessao)
    assert sincronizar.verificar(sessao) == "sucesso"
    assert sincronizar.verificar(sessao) is None


def test_sincronizacao_que_caiu_e_encerrada_e_retomada(conta, sessao):
    sessao.add(Sincronizacao(iniciada_em=agora() + timedelta(seconds=1)))
    sessao.commit()
    assert sincronizacao.situacao(sessao).mensagem == sincronizacao.INTERROMPIDA
    assert sincronizar.verificar(sessao) == "sucesso"
    assert sorted(sessao.scalars(select(Sincronizacao.resultado))) == ["falha", "sucesso"]


# O que o painel mostra


def test_pedido_pela_tela_e_situacao(api, conta, sessao):
    rota = "/api/sincronizacao"
    assert api.get(rota).json()["estado"] == "aguardando"
    rodar(sessao)
    r = api.get(rota).json()
    assert (r["estado"], r["mensagem"], r["historico_desde"]) == ("sucesso", None, str(ALVO))
    assert re.fullmatch(r"\d\d:\d\d", r["ultimo_sucesso_hora"])
    assert api.post(rota).json()["estado"] == "aguardando"
    assert sincronizar.esta_na_hora(sessao)
    conta.falhas[HRV] = [429]
    rodar(sessao)
    r = api.get(rota).json()
    assert r["estado"] == "parcial" and "reduzir o ritmo" in r["mensagem"] and r["ultimo_sucesso_dia"]
    # Com a sincronização rodando, o pedido não cria outra.
    sessao.add(Sincronizacao(iniciada_em=agora()))
    sessao.commit()
    with sincronizar.com_a_trava(1):
        assert api.post(rota).json()["estado"] == "em_andamento"
    assert sessao.get(ConexaoGarmin, 1).pedida_em is None


def test_situacao_quando_a_sincronizacao_nao_tem_como_comecar(api, conta, sessao, monkeypatch):
    rodar(sessao)
    conexao = sessao.get(ConexaoGarmin, 1)
    conexao.cadastrada_em = agora()
    sessao.commit()
    assert sincronizacao.situacao(sessao).estado == "aguardando"
    conexao.cadastrada_em -= timedelta(hours=1)
    conexao.pedida_em = agora() - timedelta(minutes=3)
    sessao.commit()
    r = sincronizacao.situacao(sessao)
    assert (r.estado, r.mensagem) == ("falha", sincronizacao.PARADA)
    monkeypatch.setattr(config, "chave_de_cifragem", SecretStr(""))
    r = sincronizacao.situacao(sessao)
    assert r.estado == "falha" and "CHAVE_DE_CIFRAGEM" in r.mensagem


def test_sem_garmin_nao_ha_o_que_sincronizar(api):
    assert api.get("/api/sincronizacao").json()["estado"] == "desconectado"
    assert api.post("/api/sincronizacao").status_code == 409


def test_apagar_os_dados_recomeca_a_carga(api, conta, sessao):
    rodar(sessao)
    api.delete("/api/garmin?dados=apagar")
    assert quantos(sessao, Progresso) == 0


def test_telas_abrem_com_dados_reais_e_atividade_sem_distancia(api, conta, sessao):
    rolo = {"typeKey": "indoor_cycling", "typeId": 25, "parentTypeId": 2}
    conta.treinos += [corrida(3, distance=None), corrida(4, distance=None, activityType=rolo)]
    rodar(sessao)
    telas = ("hoje", "treino", "evolucao", "atividades", "calendario", "comparar")
    respostas = {t: api.get(f"/api/{t}") for t in telas}
    assert {r.status_code for r in respostas.values()} == {200}
    assert respostas["hoje"].json()["noite"]["fases_em_ordem"] is False
    assert None in [a["km"] for a in respostas["atividades"].json()["itens"]]
    assert None not in [a["km"] for a in respostas["comparar"].json()["opcoes"]]


def test_falha_do_banco_no_meio_nao_deixa_dados_pela_metade(conta, sessao, monkeypatch):
    def quebrar(s, g, de, ate):
        gravador = sincronizar.sono(s, g, de, ate)

        def gravar_e_cair():
            gravador()
            s.execute(text("SELECT 1 / 0"))

        return gravar_e_cair

    monkeypatch.setattr(sincronizar, "TIPOS", sincronizar.TIPOS | {"sono": ("Sono", quebrar)})
    assert rodar(sessao) == "parcial"
    assert quantos(sessao, Noite) == 0 and sessao.get(Progresso, (1, "sono")) is None
    assert quantos(sessao, Hrv) == 366
    assert ultima(sessao).mensagem == "Sono: o painel não conseguiu guardar os dados"
