from contextlib import nullcontext
from pathlib import Path

import pytest
import requests
from garmin_personal_api import GarminPersonalApiError, HttpError
from pydantic import SecretStr

from app import cofre
from app.chave import registrar_resposta, situacao
from app.config import config
from app.datas import hoje
from app.garmin import baixar, conexao
from app.garmin.erros import GarminIndisponivel
from app.modelos import ConexaoGarmin


def cadastrar(sessao, chave):
    sessao.add(ConexaoGarmin(usuario_id=1, chave_cifrada=cofre.cifrar(chave), vence_em=hoje()))
    sessao.commit()


@pytest.fixture
def no_banco_de_teste(sessao, monkeypatch):
    """O comando abre a própria sessão. Aqui ela usa a do teste, que é desfeita no final."""
    monkeypatch.setattr(baixar, "Session", lambda _: nullcontext(sessao))
    return sessao


def test_sem_chave_fica_desligado(no_banco_de_teste, monkeypatch, capsys):
    def proibido(*_, **__):
        raise AssertionError("não deveria chamar o Garmin")

    monkeypatch.setattr(conexao, "PersonalApiAuthenticator", proibido)
    assert baixar.principal() == 0
    assert "Garmin desconectado" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("codigo", "trecho"), [(401, "recusou a chave"), (429, "reduzir o ritmo"), (503, "erro")]
)
def test_erros_sao_explicados_sem_vazar_a_resposta(codigo, trecho):
    erro = HttpError(status_code=codigo, method="GET", url="/x", response_text="dado-pessoal")
    assert trecho in conexao.explicar(erro)
    assert "dado-pessoal" not in conexao.explicar(erro)


class GarminFalso:
    def __getattr__(self, nome):
        def responder(*_, **__):
            if nome == "get_daily_hrv_summaries":
                raise HttpError(status_code=503, method="GET", url="/x", response_text="")
            return {"consulta": nome}

        return responder


def test_uma_falha_nao_impede_as_demais(monkeypatch, tmp_path):
    monkeypatch.setattr(baixar, "conectar", lambda _: nullcontext(GarminFalso()))
    monkeypatch.setattr(baixar, "PASTA", tmp_path / "dados")
    assert baixar.baixar("chave", so_testar=False) == 1
    nomes = {p.stem for p in (tmp_path / "dados").iterdir()}
    assert "hrv" not in nomes and {"sono", "atividades", "vo2-max"} <= nomes


def test_troca_a_chave_por_token_e_nao_deixa_o_token_em_disco(servidor, monkeypatch, tmp_path):
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    with conexao.conectar("chave-de-teste") as cliente:
        assert cliente.get_user_profile_settings() == {}
        assert list(Path(tmp_path).rglob("token.json"))
    assert not list(tmp_path.iterdir())
    assert [metodo for metodo, _ in servidor] == ["POST", "GET"]


def test_chave_recusada_vira_aviso_sem_a_chave_nem_a_resposta(
    servidor, no_banco_de_teste, cofre_aberto, capsys
):
    cadastrar(no_banco_de_teste, "chave-errada")
    assert baixar.principal() == 1
    erro = capsys.readouterr().err
    assert "recusou a chave" in erro
    assert "chave-errada" not in erro and "dado-pessoal" not in erro
    # O painel passa a avisar.
    assert situacao(no_banco_de_teste).estado == "recusada"


def test_chave_aceita_de_novo_tira_o_aviso(servidor, no_banco_de_teste, cofre_aberto, monkeypatch):
    cadastrar(no_banco_de_teste, "chave-de-teste")
    registrar_resposta(no_banco_de_teste, "chave-de-teste", recusada=True)
    monkeypatch.setattr("sys.argv", ["baixar", "--testar"])
    assert baixar.principal() == 0
    assert situacao(no_banco_de_teste).estado == "ultimos_dias"


def test_resposta_de_uma_chave_antiga_nao_marca_a_nova(no_banco_de_teste, cofre_aberto):
    cadastrar(no_banco_de_teste, "chave-nova")
    registrar_resposta(no_banco_de_teste, "chave-antiga", recusada=True)
    assert situacao(no_banco_de_teste).estado == "ultimos_dias"


def test_garmin_fora_do_ar_vira_aviso(no_banco_de_teste, cofre_aberto, capsys):
    cadastrar(no_banco_de_teste, "chave-de-teste")
    assert baixar.principal() == 1
    assert "Não deu para falar com o Garmin" in capsys.readouterr().err
    assert situacao(no_banco_de_teste).estado == "ultimos_dias"


def test_chave_de_cifragem_trocada_vira_aviso(no_banco_de_teste, cofre_aberto, monkeypatch, capsys):
    cadastrar(no_banco_de_teste, "chave-de-teste")
    monkeypatch.setattr(config, "chave_de_cifragem", SecretStr(""))
    assert baixar.principal() == 1
    assert "CHAVE_DE_CIFRAGEM" in capsys.readouterr().err
    assert situacao(no_banco_de_teste).estado == "ilegivel"


def test_recusa_depois_do_token_tambem_marca_a_chave(no_banco_de_teste, cofre_aberto, monkeypatch):
    class SemAcesso:
        def get_user_profile_settings(self):
            raise HttpError(status_code=403, method="GET", url="/x", response_text="")

    cadastrar(no_banco_de_teste, "chave-de-teste")
    monkeypatch.setattr(baixar, "conectar", lambda _: nullcontext(SemAcesso()))
    assert baixar.principal() == 1
    assert situacao(no_banco_de_teste).estado == "recusada"


@pytest.mark.parametrize(
    ("erro", "esperado"),
    [
        (requests.exceptions.SSLError("x"), "antivírus"),
        (requests.ConnectTimeout("x"), "não respondeu em"),
        (requests.ReadTimeout("x"), "não respondeu em"),
        (requests.ConnectionError("NameResolutionError: x"), "não encontrou o endereço"),
        (requests.exceptions.ProxyError("x"), "não conseguiu se conectar"),
        (requests.exceptions.JSONDecodeError("x", "", 0), "ao ler o perfil, .*não entende"),
        (GarminPersonalApiError("x"), "ao trocar a chave, .*não entende"),
    ],
)
def test_sem_resposta_diz_o_motivo_provavel(monkeypatch, erro, esperado):
    def falhar(_):
        raise erro

    monkeypatch.setattr(conexao, "conectar", falhar)
    with pytest.raises(GarminIndisponivel, match=esperado):
        conexao.testar("chave")


def test_endereco_que_nao_existe_e_reconhecido(monkeypatch):
    monkeypatch.setenv("GARMIN_PERSONAL_API_BASE_URL", "http://nao-existe.invalid")
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setenv("no_proxy", "*")
    with pytest.raises(GarminIndisponivel, match="não encontrou o endereço"):
        conexao.testar("chave")
