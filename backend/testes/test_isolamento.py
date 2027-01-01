"""Duas contas no mesmo painel, em conexões de verdade. Nada de uma aparece, muda ou sai pela outra."""

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta

import pytest
from alembic import command
from alembic.config import Config
from conftest import SENHA, SENHA_CIFRADA
from fastapi.testclient import TestClient
from garmin_falso import ATIVIDADES, CHAVE, DIA, corrida, treino_fit
from google_falso import entrar_com_google
from pydantic import SecretStr
from sqlalchemy import delete, event, func, inspect, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app import acesso, banco, cofre, conta, datas
from app import google as app_google
from app.banco import identificar, motor
from app.config import config
from app.conta import TENTATIVAS, resumir_nome
from app.ficticios.carregar import carregar
from app.garmin import sincronizar
from app.gravacao import travar_atividades
from app.main import app
from app.modelos import (
    PAPEL,
    Atividade,
    Base,
    ConexaoGarmin,
    Meta,
    Pagamento,
    PorConta,
    Progresso,
    Prova,
    SessaoDeAcesso,
    Sincronizacao,
    TentativaDeEntrada,
    TreinoPlanejado,
    Usuario,
)
from app.redefinir_senha import redefinir

ANA, BIA = 901, 902
APAGAR = {"confirmacao": "APAGAR TUDO"}
# Sem dados da pessoa, ou só da entrada, antes de saber quem ela é
DA_ENTRADA = {"usuario", "sessoes", "tentativas_de_entrada"}
# O painel administrativo as lê sem identificar a conta. As rotas dele são testadas em test_clientes.py.
DA_ADMINISTRACAO = {"assinaturas", "acoes_da_administracao"}
FORA = DA_ENTRADA | DA_ADMINISTRACAO
CAMINHOS = {c: m for c, m in app.openapi()["paths"].items() if not c.startswith("/api/admin/")}


def encher(conta: int, nome: str) -> None:
    """Uma linha ou mais em cada tabela da conta. As da Bia são mais novas, maiores e mais rápidas."""
    outra = conta == BIA
    with Session(motor) as s:
        s.add(Usuario(id=conta, nome=nome, senha_hash=SENHA_CIFRADA))
        s.commit()
        identificar(s, conta)
        carregar(s)

        def mudar(comando: str) -> None:
            # SQL à mão não passa pelo filtro, e um dos testes desliga a outra barreira.
            s.execute(text(f"{comando} WHERE usuario_id = {conta}"))

        if outra:
            mudar("UPDATE noites SET pontuacao = 1, inicio = NULL, fim = NULL, desvio_utc_min = NULL")
            for tabela in ("noites", "hrv", "resumos_diarios"):
                mudar(f"UPDATE {tabela} SET data = data + 400")
                mudar(f"UPDATE {tabela} SET data = data - 399")
            mudar("UPDATE atividades SET distancia_m = distancia_m * 3, nome = 'Da Bia'")
            mudar("UPDATE melhores_marcas SET valor = valor / 2")
            mudar("UPDATE meses SET vo2_corrida = 1")
        for tabela in ("noites", "hrv", "resumos_diarios", "meses", "atividades"):
            mudar(f"UPDATE {tabela} SET origem = 'garmin'")
        dia = datas.hoje() + timedelta(days=int(outra))
        s.add_all(
            [
                Prova(nome=nome, data=dia, distancia_m=10_000, tempo_desejado_s=3000),
                Meta(ano=dia.year, medida="distancia_corrida", alvo=1_000_000),
                TreinoPlanejado(data=dia, modalidade="corrida", nome=nome),
                ConexaoGarmin(chave_cifrada=cofre.cifrar(CHAVE), vence_em=dia),
                Sincronizacao(terminada_em=datetime.now(UTC), resultado="falha", mensagem=nome),
                Pagamento(
                    referencia=nome, plano="dois_esportes", centavos=2490, ordem=f"ORD-{nome}", endereco=nome
                ),
                Progresso(tipo="atividades", de=date(2026, 1, 1), ate=dia, recusas=2),
            ]
        )
        s.commit()


def entrar(nome: str) -> TestClient:
    cliente = TestClient(app)
    r = cliente.post("/api/sessoes", json={"usuario": nome, "senha": SENHA})
    cliente.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return cliente


@pytest.fixture
def limpo(migrado, cofre_aberto):
    yield
    with Session(motor) as s:
        s.execute(delete(Usuario).where(Usuario.id.in_((ANA, BIA))))
        s.execute(delete(TentativaDeEntrada))
        s.commit()


@pytest.fixture
def ana(limpo):
    encher(ANA, "ana")
    return entrar("ana")


@pytest.fixture
def bia(ana):
    encher(BIA, "bia")
    return entrar("bia")


@pytest.fixture
def como_a_api(motor_da_api, monkeypatch):
    """As rotas e a sincronização entram no banco com o usuário delas, sem poder de administrador."""
    for modulo in (banco, sincronizar):
        monkeypatch.setattr(modulo, "motor", motor_da_api)
    return motor_da_api


@pytest.fixture(params=["as duas barreiras", "só o filtro", "só o PostgreSQL"])
def barreira(request, monkeypatch):
    """Cada barreira precisa bastar sozinha."""
    if request.param != "só o filtro":  # Sem o papel, só um administrador alcança as tabelas.
        request.getfixturevalue("como_a_api")
    if request.param == "só o filtro":
        monkeypatch.setattr(banco, "PAPEL", "none")
    if request.param == "só o PostgreSQL":
        event.remove(Session, "do_orm_execute", banco._filtrar_pela_conta)
        yield
        event.listen(Session, "do_orm_execute", banco._filtrar_pela_conta)
    else:
        yield


def guardado(conta: int) -> dict[str, list[str]]:
    """Tudo o que é da conta, lido por fora do painel."""
    with motor.connect() as c:
        return {
            t.name: sorted(
                c.scalars(text(f"SELECT t::text FROM {t.name} t WHERE usuario_id = :c"), {"c": conta})
            )
            for t in Base.metadata.sorted_tables
            if t.name not in FORA
        }


def telas(cliente: TestClient) -> dict[str, object]:
    respostas = {}
    for caminho, metodos in CAMINHOS.items():
        if "get" in metodos and "{" not in caminho and caminho not in ("/saude", "/api/conta"):
            r = cliente.get(caminho)
            assert r.status_code == 200, caminho
            respostas[caminho] = r.json()
    respostas["/api/dados"].pop("exportado_em")
    return respostas


def test_nada_da_bia_aparece_nas_telas_da_ana(ana, barreira):
    antes = telas(ana)
    encher(BIA, "bia")
    assert telas(ana) == antes
    da_bia = telas(entrar("bia"))
    # As duas têm dados diferentes, então a igualdade acima diz alguma coisa.
    iguais = {c for c in antes if antes[c] == da_bia[c]}
    assert iguais <= {"/api/sincronizacao", "/api/garmin", "/api/situacao", "/api/eu"}


def test_o_id_de_outra_conta_nao_existe(ana, bia, barreira):
    antes = guardado(ANA)
    with Session(motor) as s:
        identificar(s, ANA)
        ids = {t: s.scalars(select(t.id).limit(1)).one() for t in (Atividade, Prova, Meta, TreinoPlanejado)}
    dia = str(datas.hoje())
    corpos = {
        "/api/atividades/{id}": (Atividade, None),
        "/api/atividades/{id}/tipo": (Atividade, {"tipo": "longao"}),
        "/api/metas/provas/{id}": (
            Prova,
            {"nome": "x", "data": dia, "distancia_m": 5000, "tempo_desejado_s": 1500},
        ),
        "/api/metas/anuais/{id}": (
            Meta,
            {"ano": datas.hoje().year, "medida": "distancia_pedal", "alvo": 5000},
        ),
        "/api/planilha/treinos/{id}": (TreinoPlanejado, {"data": dia, "modalidade": "pedal", "nome": "x"}),
    }
    com_id = {c for c in CAMINHOS if "{" in c}
    assert com_id == set(corpos), "Rota nova com id: inclua aqui"
    for caminho in com_id:
        tabela, corpo = corpos[caminho]
        for metodo in CAMINHOS[caminho]:
            pedido = {"json": corpo} if metodo == "put" else {}
            r = bia.request(metodo.upper(), caminho.replace("{id}", str(ids[tabela])), **pedido)
            assert r.status_code == 404, (metodo, caminho)
    assert bia.get(f"/api/comparar?a={ids[Atividade]}").status_code == 404
    assert guardado(ANA) == antes


@pytest.mark.parametrize(
    ("metodo", "caminho", "corpo"),
    [
        ("DELETE", "/api/planilha", None),
        ("DELETE", "/api/garmin?dados=apagar", None),
        ("DELETE", "/api/dados", APAGAR),
    ],
)
def test_apagar_o_que_e_da_bia_nao_toca_na_ana(ana, bia, barreira, metodo, caminho, corpo):
    antes, da_bia = guardado(ANA), guardado(BIA)
    assert bia.request(metodo, caminho, json=corpo).is_success
    assert guardado(ANA) == antes
    assert guardado(BIA) != da_bia
    assert ana.get("/api/hoje").status_code == 200
    if caminho == "/api/dados":
        assert not any(guardado(BIA).values())
        assert bia.get("/api/hoje").status_code == 401


def test_as_duas_podem_enviar_o_mesmo_treino(ana, bia, barreira):
    """Quem treina junto tem arquivos que começam na mesma hora."""
    arquivo = treino_fit()
    assert ana.post("/api/atividades/arquivo", content=arquivo).status_code == 201
    antes = guardado(ANA)
    assert bia.post("/api/atividades/arquivo", content=arquivo).status_code == 201
    assert bia.post("/api/atividades/arquivo", content=arquivo).status_code == 409
    assert guardado(ANA) == antes


def test_sincronizar_uma_conta_nao_apaga_os_treinos_da_outra(ana, bia, barreira, falso, monkeypatch):
    """A lista do Garmin de uma pessoa não tem os treinos da outra, que não podem sair por isso."""
    monkeypatch.setattr(datas, "hoje", lambda: DIA)
    falso.respostas = {ATIVIDADES: [corrida(1)]}
    antes = guardado(ANA)
    with Session(motor) as s:
        identificar(s, BIA)
        sincronizar.sincronizar(s, CHAVE)
        nomes = set(s.scalars(select(Atividade.id_origem)))
    assert "1" in nomes
    assert guardado(ANA) == antes


@pytest.mark.parametrize("acao", ["enviar", "apagar", "apagar durante uma entrada"])
def test_ninguem_trava_com_a_sincronizacao_nem_com_a_entrada(ana, acao):
    """Uma transação no meio do caminho ainda grava linhas da conta enquanto o outro pedido espera."""

    def pedir():
        if acao == "enviar":
            return ana.post("/api/atividades/arquivo", content=treino_fit())
        return ana.request("DELETE", "/api/dados", json=APAGAR)

    esperando = text(
        "SELECT count(*) FROM pg_stat_activity"
        " WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )
    if acao == "apagar durante uma entrada":
        with Session(motor) as s:
            s.add(TentativaDeEntrada(em=datetime.now(UTC), nome_hash=resumir_nome("ana")))
            s.commit()
    # Se o teste falhar, a sessão fecha primeiro e solta o pedido que espera por ela.
    livre = motor.execution_options(isolation_level="AUTOCOMMIT")
    with ThreadPoolExecutor(1) as fora, livre.connect() as c, Session(motor) as s:
        if acao == "apagar durante uma entrada":
            s.execute(delete(TentativaDeEntrada))
            com_a_conta = select(Usuario.id).where(Usuario.id == ANA).with_for_update(nowait=True)
            nova = SessaoDeAcesso(token_hash="x" * 64, usuario_id=ANA, expira_em=datetime.now(UTC))
        else:
            identificar(s, ANA)
            s.scalar(select(ConexaoGarmin.cadastrada_em).with_for_update(read=True))
            travar_atividades(s)
            nova = Prova(nome="Nova", data=DIA, distancia_m=1000, tempo_desejado_s=300)
        resposta = fora.submit(pedir)
        limite = time.monotonic() + 10
        while not c.scalar(esperando):
            assert time.monotonic() < limite and not resposta.done()
            time.sleep(0.02)
        if acao == "apagar durante uma entrada":
            # Quem espera pelas tentativas ainda não pode ter bloqueado a conta.
            assert s.scalar(com_a_conta) == ANA
        s.add(nova)
        s.commit()
        assert resposta.result(10).status_code == (201 if acao == "enviar" else 204)


def test_o_problema_de_uma_conta_nao_para_a_sincronizacao_das_outras(
    ana, bia, como_a_api, falso, monkeypatch, caplog
):
    monkeypatch.setattr(datas, "hoje", lambda: DIA)
    with Session(motor) as s:
        identificar(s, ANA)
        s.scalars(select(ConexaoGarmin)).one().chave_cifrada = b"estragada"
        s.commit()
    avisadas: set[int] = set()
    for _ in range(2):
        resultados = sincronizar.verificar_todas(avisadas, agora=True)
        assert resultados[0] == "falha" and resultados[1] is not None
    assert avisadas == {ANA}
    assert caplog.text.count(f"da conta {ANA} está parada") == 1
    with Session(motor) as s:
        identificar(s, BIA)
        assert len(s.scalars(select(Sincronizacao)).all()) == 3


def test_toda_tabela_da_pessoa_tem_as_duas_barreiras(migrado):
    """Uma tabela nova só entra em FORA se não tiver dados da pessoa."""
    das_contas = {m.class_.__tablename__ for m in Base.registry.mappers if issubclass(m.class_, PorConta)}
    assert das_contas == set(Base.metadata.tables) - FORA
    regras = text("SELECT tablename FROM pg_policies WHERE roles = ARRAY[CAST(:papel AS name)]")
    ligadas = text("SELECT relname FROM pg_class WHERE relrowsecurity AND relkind = 'r'")
    with motor.connect() as c:
        esperadas = das_contas | {"usuario", "sessoes", "assinaturas"}
        assert set(c.scalars(regras, {"papel": PAPEL})) == esperadas
        assert set(c.scalars(ligadas)) == esperadas | DA_ADMINISTRACAO
        for tabela in das_contas | {"sessoes", "tentativas_de_entrada"}:
            for acao in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                assert c.scalar(
                    text("SELECT has_table_privilege(:p, :t, :a)"), dict(p=PAPEL, t=tabela, a=acao)
                )
    for tabela in das_contas:
        dona = next(c for c in inspect(motor).get_columns(tabela) if c["name"] == "usuario_id")
        assert not dona["nullable"]


def test_sql_escrito_a_mao_tambem_so_ve_a_propria_conta(ana, bia):
    with Session(motor) as s:
        identificar(s, ANA)
        assert set(s.scalars(text("SELECT usuario_id FROM noites"))) == {ANA}
        assert list(s.scalars(text("SELECT nome FROM usuario"))) == ["ana"]
        assert s.execute(text("DELETE FROM provas")).rowcount == 1
        s.commit()
        # Em outra transação da mesma sessão, a regra continua.
        assert set(s.scalars(text("SELECT usuario_id FROM atividades"))) == {ANA}
        with pytest.raises(DBAPIError, match="InsufficientPrivilege"):
            s.execute(
                text(f"INSERT INTO hrv (usuario_id, data, origem) VALUES ({BIA}, '2020-01-01', 'garmin')")
            )
    assert len(guardado(BIA)["provas"]) == 1
    with motor.connect() as c:
        assert c.scalar(text("SELECT current_user")) == motor.url.username


def test_sem_conta_identificada_nada_aparece_nem_e_gravado(ana):
    with Session(motor) as s:
        assert not s.scalars(select(Atividade)).all()
        s.add(Prova(nome="Sem dona", data=DIA, distancia_m=1000, tempo_desejado_s=300))
        with pytest.raises(DBAPIError):
            s.commit()


def test_a_migracao_entrega_tudo_a_conta_que_ja_existia(ana):
    alembic = Config("alembic.ini")
    antes = guardado(ANA)
    try:
        command.downgrade(alembic, "0012")
        with motor.connect() as c:
            assert c.scalar(text("SELECT id FROM usuario")) == 1
            assert c.scalar(text("SELECT count(*) FROM noites")) == len(antes["noites"])
    finally:
        command.upgrade(alembic, "head")
        with motor.begin() as c:
            depois = {t: len(linhas) for t, linhas in guardado(1).items()}
            c.execute(text("DELETE FROM usuario WHERE id = 1"))
    # Os pagamentos não existiam na versão anterior.
    assert depois | {"pagamentos": 1} == {t: len(linhas) for t, linhas in antes.items()}


def test_a_versao_anterior_recusa_mais_de_uma_conta(ana, bia):
    with pytest.raises(DBAPIError):
        command.downgrade(Config("alembic.ini"), "0012")
    assert guardado(ANA)["noites"]


def test_a_api_nao_alcanca_os_dados_sem_identificar_a_conta(ana, bia, como_a_api):
    """Uma consulta escrita à mão que esqueça a conta é recusada, em vez de mostrar dados de alguém."""
    with como_a_api.connect() as c:
        limites = "SELECT rolsuper, rolbypassrls, rolcreatedb, rolcreaterole FROM pg_roles"
        assert not any(c.execute(text(f"{limites} WHERE rolname = current_user")).one())
        assert c.scalar(text("SELECT current_user")) == acesso.USUARIO_DA_API
        for tabela in Base.metadata.tables:
            for acao in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE"):
                pode = c.scalar(text("SELECT has_table_privilege(:t, :a)"), {"t": tabela, "a": acao})
                da_entrada = tabela in DA_ENTRADA and acao in ("SELECT", "INSERT", "DELETE")
                assert not pode or da_entrada or (tabela in DA_ADMINISTRACAO and acao != "TRUNCATE"), (
                    tabela,
                    acao,
                )
        for comando in ("SELECT * FROM noites", "DELETE FROM usuario", "CREATE TABLE x (y int)"):
            with pytest.raises(DBAPIError, match="InsufficientPrivilege"):
                c.execute(text(comando))
            c.rollback()
    with Session(como_a_api) as s:
        identificar(s, ANA)
        assert set(s.scalars(text("SELECT usuario_id FROM noites"))) == {ANA}


def test_criar_a_conta_como_a_api(limpo, como_a_api, google, monkeypatch):
    """O primeiro acesso inteiro, com os dados de exemplo, a entrada e a exclusão."""
    monkeypatch.setattr(config, "dados_ficticios", True)
    cliente = TestClient(app)
    criada = entrar_com_google(cliente, google)
    assert criada.status_code == 201
    cliente.headers["Authorization"] = f"Bearer {criada.json()['token']}"
    try:
        assert cliente.get("/api/hoje").json()["dias"]
    finally:
        assert cliente.request("DELETE", "/api/dados", json=APAGAR).status_code == 204
    assert cliente.get("/api/conta").json()["configurada"] is False


def test_senhas_erradas_de_uma_conta_nao_bloqueiam_a_outra(ana, bia, como_a_api):
    def tentar(nome, senha):
        return TestClient(app).post("/api/sessoes", json={"usuario": nome, "senha": senha}).status_code

    # O nome conta igual, com maiúsculas ou espaços a mais.
    assert [tentar(n, "senha-errada-1") for n in ("ana", " ANA ") * 5] == [401] * TENTATIVAS
    assert tentar("ana", SENHA) == 429
    assert tentar("bia", "senha-errada-1") == 401
    # Entrar em uma conta zera só as tentativas dela.
    assert tentar("bia", SENHA) == 201
    assert tentar("ana", SENHA) == 429
    # Apagar a conta da Bia não desfaz o bloqueio da Ana.
    assert bia.request("DELETE", "/api/dados", json=APAGAR).status_code == 204
    assert tentar("ana", SENHA) == 429


def test_ligar_ao_google_e_recuperar_como_a_api(ana, bia, como_a_api, google):
    """Com o usuário da API no banco, cada passo só mexe na própria conta."""
    antes = guardado(BIA)
    ligada = entrar_com_google(ana, google, "sub-da-ana")
    assert ligada.status_code == 201
    assert ana.get("/api/hoje").status_code == 401
    ana.headers["Authorization"] = f"Bearer {ligada.json()['token']}"
    assert ana.get("/api/hoje").status_code == 200
    # Ao ligar a conta da Bia, a conta Google da Ana é recusada, e não leva a Bia para a conta da Ana.
    assert entrar_com_google(bia, google, "sub-da-ana").status_code == 409
    assert bia.get("/api/hoje").status_code == 200
    assert ana.get("/api/metas").json() != bia.get("/api/metas").json()
    with Session(como_a_api) as s:
        assert redefinir(s, "outra-senha-456", f"conta-{ANA}") == f"conta-{ANA}"
    assert ana.get("/api/hoje").status_code == 401
    assert bia.get("/api/hoje").status_code == 200
    assert guardado(BIA) == antes


def test_ligar_durante_a_conferencia_da_senha_nao_deixa_sessao(ana, como_a_api, google, monkeypatch):
    conferir = conta.cifra.verify

    class LigaNoMeio:
        def verify(self, *valores):
            conferir(*valores)
            assert entrar_com_google(ana, google).status_code == 201

    monkeypatch.setattr(conta, "cifra", LigaNoMeio())
    r = TestClient(app).post("/api/sessoes", json={"usuario": "ana", "senha": SENHA})
    assert r.status_code == 401
    with Session(motor) as s:
        assert s.scalar(select(func.count()).select_from(SessaoDeAcesso)) == 1


@pytest.mark.parametrize(("no_meio", "esperado"), [("sub-1", 201), ("sub-2", 403)])
def test_duas_ligacoes_ao_mesmo_tempo(ana, como_a_api, google, monkeypatch, no_meio, esperado):
    ler, vezes = app_google.sessao_valida, []

    def outra_liga_antes(s, credencial):
        sessao = ler(s, credencial)
        vezes.append(1)
        if len(vezes) == 1:
            assert entrar_com_google(ana, google, no_meio).status_code == 201
        return sessao

    monkeypatch.setattr(app_google, "sessao_valida", outra_liga_antes)
    assert entrar_com_google(ana, google, "sub-1").status_code == esperado


def test_sem_senha_a_api_nao_e_liberada(migrado, monkeypatch, capsys):
    monkeypatch.setattr(config, "postgres_password_api", SecretStr(""))
    assert acesso.principal() == 1
    assert "POSTGRES_PASSWORD_API" in capsys.readouterr().err


def test_cada_conta_so_ve_e_muda_o_proprio_sexo(como_a_api, ana, bia):
    assert ana.put("/api/eu", json={"sexo": "feminino"}).status_code == 204
    assert bia.get("/api/eu").json()["sexo"] is None
    assert bia.put("/api/eu", json={"sexo": "outro"}).status_code == 204
    assert ana.get("/api/eu").json()["sexo"] == "feminino"
