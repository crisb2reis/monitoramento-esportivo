"""Backup e restauração completos, em um banco separado que é criado e apagado aqui."""

import base64
import json
import logging
import os
from datetime import UTC, date, datetime, timedelta

import pytest
from alembic import command
from pydantic import SecretStr
from sqlalchemy import create_engine, delete, func, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import banco, copia, registros
from app.chave import chave_salva
from app.cofre import CofreFechado, cifrar
from app.config import config
from app.datas import hoje
from app.ficticios.carregar import carregar
from app.modelos import (
    Assinatura,
    Atividade,
    Base,
    ConexaoGarmin,
    Meta,
    Noite,
    Prova,
    SessaoDeAcesso,
    TreinoPlanejado,
    Usuario,
    Volta,
)

NOVA_PROVA = {"nome": "Prova inventada", "data": date(2027, 5, 1), "distancia_m": 21_097}


@pytest.fixture
def outro_banco(monkeypatch):
    """Um banco vazio, no lugar do motor do painel."""
    url = make_url(os.environ["DATABASE_URL"])
    nome = f"{url.database.removesuffix('_teste')}_copia_teste"
    with banco.motor.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{nome}"'))
        c.execute(text(f'CREATE DATABASE "{nome}"'))
    motor = create_engine(url.set(database=nome))
    monkeypatch.setattr(banco, "motor", motor)
    monkeypatch.setattr(copia, "motor", motor)
    yield motor
    motor.dispose()
    monkeypatch.undo()
    with banco.motor.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        c.execute(text(f'DROP DATABASE "{nome}"'))


@pytest.fixture
def cheio(outro_banco, cofre_aberto):
    """Dados em todas as tabelas que importam, com texto, listas, JSON e nulos."""
    command.upgrade(copia._alembic(), "head")
    with Session(outro_banco) as s:
        s.add(Usuario(id=1, nome="Atleta\tcom \\ acento é\n", senha_hash="resumo"))
        s.commit()
        banco.identificar(s, 1)
        carregar(s)
        s.execute(text("UPDATE atividades SET origem = 'garmin'"))
        id_ = s.scalar(select(func.min(Atividade.id)))
        s.add_all(
            [
                ConexaoGarmin(usuario_id=1, chave_cifrada=cifrar("chave-inventada"), vence_em=hoje()),
                Prova(**NOVA_PROVA, tempo_desejado_s=7200),
                Meta(ano=2027, medida="distancia_corrida", alvo=1_000_000),
                TreinoPlanejado(data=hoje(), modalidade="corrida", nome="Rodagem", observacoes="a\nb"),
                Volta(atividade_id=id_, numero=99, distancia_m=1000, duracao_s=300),
                SessaoDeAcesso(token_hash="x", usuario_id=1, expira_em=datetime.now(UTC) + timedelta(days=1)),
            ]
        )
        s.commit()
    return outro_banco


def conteudo(motor) -> dict[str, list]:
    with motor.connect() as c:
        return {
            t.name: [tuple(map(str, x)) for x in c.execute(select(t).order_by(*t.primary_key.columns))]
            for t in Base.metadata.sorted_tables
        }


def esvaziar(motor) -> None:
    with motor.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE"))
        c.execute(text("CREATE SCHEMA public"))


def test_restauracao_completa_em_banco_vazio(cheio, tmp_path):
    antes = conteudo(cheio)
    arquivo = copia.fazer_agora(tmp_path)
    esvaziar(cheio)
    assert copia.principal(["restaurar", str(arquivo)]) == 0
    depois = conteudo(cheio)
    assert antes.pop("sessoes") and not depois.pop("sessoes")
    assert depois == antes
    assert all(
        depois[t]
        for t in ("provas", "metas", "treinos_planejados", "usuario", "voltas", "noites", "conexao_garmin")
    )
    with Session(cheio) as s:
        banco.identificar(s, 1)
        assert chave_salva(s) == "chave-inventada"
        # O próximo cadastro não repete um id.
        s.add(Prova(**NOVA_PROVA, tempo_desejado_s=7000))
        s.commit()


def test_o_arquivo_nao_mostra_nada_sem_a_chave(cheio, tmp_path, monkeypatch, capsys):
    arquivo = copia.fazer_agora(tmp_path)
    bruto = arquivo.read_bytes()
    # Textos longos: "Prova" sozinha aparece por acaso, de vez em quando, nos 580 mil caracteres cifrados.
    # O nome da tabela fica à vista em um pacote que não foi cifrado.
    for lido in (bruto, base64.urlsafe_b64decode(bruto)):
        assert b"Prova inventada" not in lido and b"treinos_planejados" not in lido and lido[:2] != b"PK"
    esvaziar(cheio)
    monkeypatch.setattr(config, "chave_de_cifragem", SecretStr("A" * 43 + "="))
    assert copia.principal(["restaurar", str(arquivo)]) == 1
    assert "outra CHAVE_DE_CIFRAGEM" in capsys.readouterr().err
    assert inspect(cheio).get_table_names() == []


def test_nao_restaura_por_cima_dos_dados_da_pessoa(cheio, tmp_path, capsys):
    arquivo = copia.fazer_agora(tmp_path)
    antes = conteudo(cheio)
    assert copia.principal(["restaurar", str(arquivo)]) == 1
    assert "já tem uma conta ou dados seus" in capsys.readouterr().err
    assert conteudo(cheio) == antes


def test_painel_recem_instalado_aceita_a_restauracao(cheio, tmp_path):
    arquivo = copia.fazer_agora(tmp_path)
    antes = conteudo(cheio)
    esvaziar(cheio)
    command.upgrade(copia._alembic(), "head")
    assert not conteudo(cheio)["atividades"]
    copia.restaurar(arquivo)
    assert conteudo(cheio)["atividades"] == antes["atividades"]


@pytest.mark.parametrize("estrago", ["cortado", "trocado", "sumiu"])
def test_copia_danificada_nao_toca_no_banco(cheio, tmp_path, capsys, estrago):
    arquivo = copia.fazer_agora(tmp_path)
    esvaziar(cheio)
    if estrago == "sumiu":
        arquivo.unlink()
    else:
        bruto = arquivo.read_bytes()
        arquivo.write_bytes(bruto[:-50] if estrago == "cortado" else bruto[:99] + b"AAAA" + bruto[103:])
    assert copia.principal(["restaurar", str(arquivo)]) == 1
    assert capsys.readouterr().err
    assert inspect(cheio).get_table_names() == []


def test_uma_por_dia_e_so_as_mais_recentes(cheio, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "guardar_copias", 3)
    outro = tmp_path / "anotacoes.txt"
    outro.write_text("não é cópia")
    for i in range(5):
        monkeypatch.setattr(copia, "hoje", lambda i=i: date(2026, 12, 30) + timedelta(days=i))
        assert copia.se_faltar(tmp_path)
        assert not copia.se_faltar(tmp_path)
    nomes = sorted(p.name for p in tmp_path.iterdir())
    assert nomes == [
        "anotacoes.txt",
        "painel-2027-01-01.copia",
        "painel-2027-01-02.copia",
        "painel-2027-01-03.copia",
    ]


def test_copia_na_hora_nao_troca_a_do_dia_nem_entra_no_rodizio(cheio, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "guardar_copias", 1)
    na_hora = copia.fazer_agora(tmp_path)
    do_dia = copia.fazer_a_do_dia(tmp_path)
    futura = tmp_path / "painel-2099-01-01.copia"
    futura.write_bytes(b"")
    copia.fazer_a_do_dia(tmp_path)
    assert set(tmp_path.iterdir()) == {na_hora, do_dia}


def test_painel_vazio_nao_toma_o_lugar_das_copias_boas(cheio, tmp_path):
    with Session(cheio) as s:
        banco.identificar(s, 1)
        for tabela in (Prova, Meta, TreinoPlanejado, ConexaoGarmin, Atividade):
            s.execute(delete(tabela))
        s.commit()
        banco.identificar(s, None)
        # Um cliente que acabou de entrar também não.
        s.add(Usuario(id=2, google_sub="novo"))
        s.flush()
        s.add(Assinatura(usuario_id=2, plano="teste"))
        s.commit()
        assert not copia.se_faltar(tmp_path)
        assert not tmp_path.exists() or not list(tmp_path.iterdir())
        s.get(Assinatura, 2).plano = "dois_esportes"
        s.commit()
    assert copia.se_faltar(tmp_path)


def test_linha_recusada_pelo_banco_nao_aparece_no_erro(cheio, tmp_path, monkeypatch, capsys):
    arquivo = copia.fazer_agora(tmp_path)
    manifesto, dados = copia.abrir(arquivo)
    dados["hrv"] = dados["hrv"].replace(b"ficticio", b"\\N")
    monkeypatch.setattr(copia, "abrir", lambda _: (manifesto, dados))
    esvaziar(cheio)
    assert copia.principal(["restaurar", str(arquivo)]) == 1
    saida = "".join(capsys.readouterr())
    assert "O banco recusou a operação (NotNullViolation)" in saida
    assert "Failing row" not in saida and "2026-" not in saida
    assert not conteudo(cheio)["usuario"]


@pytest.mark.parametrize("onde", ["copia", "atualizacao"])
def test_falhas_do_banco_tem_mensagem_propria(cheio, tmp_path, monkeypatch, capsys, onde):
    arquivo = copia.fazer_agora(tmp_path)
    esvaziar(cheio)
    if onde == "atualizacao":
        original = command.upgrade

        def falhar_no_fim(alembic, revisao):
            if revisao == "head":
                raise IntegrityError("valor-pessoal", None, Exception())
            original(alembic, revisao)

        monkeypatch.setattr(copia.command, "upgrade", falhar_no_fim)
        esperado = "Os dados foram carregados"
    else:
        monkeypatch.setattr(copia, "motor", create_engine("postgresql+psycopg://x:x@localhost:9/x"))
        esperado = "O banco não respondeu"
    assert copia.principal(["restaurar", str(arquivo)]) == 1
    erro = capsys.readouterr().err
    assert esperado in erro and "valor-pessoal" not in erro


def test_sem_chave_de_cifragem_nao_ha_copia(cheio, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "chave_de_cifragem", SecretStr(""))
    with pytest.raises(CofreFechado):
        copia.fazer_agora(tmp_path)
    assert not list(tmp_path.iterdir())


def test_registro_em_json_sem_o_texto_do_erro():
    formato = registros.LinhaDeJson()
    registros.execucao.set(7)
    try:
        raise ValueError("valor-pessoal")
    except ValueError as erro:
        dados = (type(erro), erro, erro.__traceback__)
    evento = logging.LogRecord("app.x", logging.ERROR, "", 0, "Falhou: %d", (3,), dados)
    linha = formato.format(evento)
    registros.execucao.set(None)
    lida = json.loads(linha)
    assert (lida["execucao"], lida["mensagem"], lida["erro"]) == (7, "Falhou: 3", "ValueError")
    assert "valor-pessoal" not in linha


def test_noites_continuam_disponiveis_para_as_telas(cheio, tmp_path):
    """A cópia não segura o banco: só lê."""
    copia.fazer_agora(tmp_path)
    with Session(cheio) as s:
        banco.identificar(s, 1)
        assert s.scalar(select(func.count()).select_from(Noite)) > 0
