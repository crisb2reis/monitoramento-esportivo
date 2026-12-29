import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from garmin_personal_api import HttpError

from app.config import Config
from app.garmin import baixar, conexao


def test_sem_chave_fica_desligado(monkeypatch, capsys):
    def proibido(*_, **__):
        raise AssertionError("não deveria chamar o Garmin")

    monkeypatch.setattr(conexao, "PersonalApiAuthenticator", proibido)
    for chave in ("", "   "):
        with pytest.raises(conexao.GarminDesligado), conexao.conectar(Config(garmin_personal_api_key=chave)):
            pass
    assert baixar.principal() == 0
    assert "Garmin desligado" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("codigo", "trecho"), [(401, "recusou a chave"), (429, "reduzir o ritmo"), (503, "erro")]
)
def test_erros_sao_explicados_sem_vazar_a_resposta(codigo, trecho):
    erro = HttpError(status_code=codigo, method="GET", url="/x", response_text="dado-pessoal")
    assert trecho in conexao.explicar(erro)
    assert "dado-pessoal" not in conexao.explicar(erro)


def test_chave_nao_aparece_na_configuracao():
    assert "segredo" not in repr(Config(garmin_personal_api_key="segredo"))


class GarminFalso:
    def __getattr__(self, nome):
        def responder(*_, **__):
            if nome == "get_daily_hrv_summaries":
                raise HttpError(status_code=503, method="GET", url="/x", response_text="")
            return {"consulta": nome}

        return responder


def test_uma_falha_nao_impede_as_demais(monkeypatch, tmp_path):
    from contextlib import nullcontext

    monkeypatch.setattr(baixar, "conectar", lambda _: nullcontext(GarminFalso()))
    monkeypatch.setattr(baixar, "PASTA", tmp_path / "dados")
    assert baixar.baixar(so_testar=False) == 1
    nomes = {p.stem for p in (tmp_path / "dados").iterdir()}
    assert "hrv" not in nomes and {"sono", "atividades", "vo2-max"} <= nomes


@pytest.fixture
def servidor(monkeypatch):
    """Garmin de mentira, neste computador, que confere a troca da chave pelo token."""
    corpo = base64.urlsafe_b64encode(json.dumps({"exp": 4102444800}).encode()).decode().rstrip("=")
    token = f"a.{corpo}.b"
    pedidos = []

    class Garmin(BaseHTTPRequestHandler):
        def responder(self, esperado: str, resposta: str) -> None:
            pedidos.append((self.command, self.path))
            certo = self.headers["Authorization"] == esperado
            self.send_response(200 if certo else 401)
            self.end_headers()
            self.wfile.write((resposta if certo else "dado-pessoal").encode())

        def do_POST(self):
            self.responder("ApiKey chave-de-teste", token)

        def do_GET(self):
            self.responder(f"Bearer {token}", "{}")

        def log_message(self, *_):
            pass

    http = HTTPServer(("127.0.0.1", 0), Garmin)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    monkeypatch.setenv("GARMIN_PERSONAL_API_BASE_URL", f"http://127.0.0.1:{http.server_port}")
    yield pedidos
    http.shutdown()
    http.server_close()


def test_troca_a_chave_por_token_e_nao_deixa_o_token_em_disco(servidor, monkeypatch, tmp_path):
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    with conexao.conectar(Config(garmin_personal_api_key=" chave-de-teste ")) as cliente:
        assert cliente.get_user_profile_settings() == {}
        assert list(Path(tmp_path).rglob("token.json"))
    assert not list(tmp_path.iterdir())
    assert [metodo for metodo, _ in servidor] == ["POST", "GET"]


def test_chave_recusada_vira_aviso_sem_a_chave_nem_a_resposta(servidor, monkeypatch, capsys):
    monkeypatch.setattr(baixar, "config", Config(garmin_personal_api_key="chave-errada"))
    assert baixar.principal() == 1
    erro = capsys.readouterr().err
    assert "recusou a chave" in erro
    assert "chave-errada" not in erro and "dado-pessoal" not in erro


def test_garmin_fora_do_ar_vira_aviso(monkeypatch, capsys):
    monkeypatch.setattr(baixar, "config", Config(garmin_personal_api_key="chave-de-teste"))
    assert baixar.principal() == 1
    assert "Não deu para falar com o Garmin" in capsys.readouterr().err
