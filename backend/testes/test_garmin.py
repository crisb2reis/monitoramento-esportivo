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
