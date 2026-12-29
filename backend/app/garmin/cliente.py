"""Consultas ao Garmin, uma por vez, com renovação do token e tratamento de cada tipo de falha.

O cliente oficial cuida dos endereços e do formato dos pedidos. Só este módulo conhece os limites da API.
"""

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import requests
from garmin_personal_api import (
    GarminPersonalApiClient,
    GarminPersonalApiError,
    HttpError,
    PersonalApiAuthenticator,
)
from sqlalchemy.orm import Session

from ..chave import registrar_resposta
from .erros import ChaveRecusada, ConsultaRecusada, GarminIndisponivel, LimiteAtingido

# O Garmin não publica o limite de uso. Um pedido por segundo é uma escolha conservadora.
INTERVALO_S = 1.0
# Espera máxima por uma resposta
TEMPO_MAXIMO_S = 30
# O token dura cerca de 24 horas. Troca um pouco antes, para não vencer no meio de um pedido.
MARGEM_DO_TOKEN_S = 300
# Espera antes de cada nova tentativa depois de uma falha passageira
ESPERAS_S = (2, 8)
# Dias em um pedido. Sono e Body Battery aceitam até 31, e um período maior volta com erro 400.
DIAS_POR_PEDIDO = 28
# Páginas maiores que cerca de 60 atividades voltam com erro 500.
ATIVIDADES_POR_PAGINA = 50


def periodos(de: date, ate: date, dias: int) -> Iterator[tuple[date, date]]:
    """Divide o período, com os dois extremos incluídos."""
    while de <= ate:
        fim = min(ate, de + timedelta(days=dias - 1))
        yield de, fim
        de = fim + timedelta(days=1)


def itens(resposta: Any, campo: str | None = None) -> list[dict]:
    """A lista da resposta. Vazia quando o Garmin responde sem conteúdo."""
    if campo and isinstance(resposta, dict):
        resposta = resposta.get(campo)
    return [x for x in resposta if isinstance(x, dict)] if isinstance(resposta, list) else []


class Garmin:
    """Usar com `with`. O token fica em uma pasta temporária, apagada ao sair."""

    def __init__(self, chave: str) -> None:
        self._chave = chave.strip()
        self._ultimo_pedido: float | None = None
        # Registros em formato desconhecido, que a leitura deixou de fora
        self.pulados = 0

    def __enter__(self) -> "Garmin":
        # Aspas ou quebras de linha coladas junto nem chegariam a ser enviadas.
        if not self._chave or not all("!" <= letra <= "~" for letra in self._chave):
            raise ChaveRecusada
        self._pasta = TemporaryDirectory()
        self._sessao = requests.Session()
        self._autenticador = PersonalApiAuthenticator(
            session=self._sessao,
            timeout=TEMPO_MAXIMO_S,
            bearer_token_cache_file=Path(self._pasta.name) / "token.json",
        )
        self._cliente = GarminPersonalApiClient("", session=self._sessao, timeout=TEMPO_MAXIMO_S)
        try:
            self._renovar()
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_: object) -> None:
        self._sessao.close()
        self._pasta.cleanup()

    def _tentar(self, pedido: Callable[[], Any]) -> Any:
        """Repete só as falhas passageiras. HttpError 4xx, exceto 429, sobe para quem chamou."""
        for espera in (*ESPERAS_S, None):
            if self._ultimo_pedido is not None:
                time.sleep(max(0.0, self._ultimo_pedido + INTERVALO_S - time.monotonic()))
            try:
                return pedido()
            except HttpError as erro:
                if erro.status_code == 429:
                    raise LimiteAtingido from None
                if erro.status_code < 500:
                    raise
            except requests.RequestException:
                pass
            except GarminPersonalApiError:
                # Arquivo vazio ou token em um formato desconhecido
                raise ConsultaRecusada from None
            finally:
                self._ultimo_pedido = time.monotonic()
            if espera is not None:
                time.sleep(espera)
        raise GarminIndisponivel

    def _renovar(self) -> None:
        try:
            token = self._tentar(lambda: self._autenticador.obtain_token(self._chave, force_refresh=True))
        except HttpError as erro:
            if erro.status_code in (401, 403):
                raise ChaveRecusada from None
            raise ConsultaRecusada(erro.status_code) from None
        except ConsultaRecusada:
            # O token veio em um formato desconhecido. Não tem a ver com a consulta que viria depois.
            raise GarminIndisponivel from None
        self._vence = token.expires_at
        self._cliente.update_bearer_token(token.access_token)

    def _consultar(self, pedido: Callable[[GarminPersonalApiClient], Any]) -> Any:
        if time.time() > self._vence - MARGEM_DO_TOKEN_S:
            self._renovar()
        try:
            return self._tentar(lambda: pedido(self._cliente))
        except HttpError as erro:
            if erro.status_code != 401:
                raise ConsultaRecusada(erro.status_code) from None
        # Token vencido ou cancelado antes da hora. Se a chave também não valer, a troca avisa.
        self._renovar()
        try:
            return self._tentar(lambda: pedido(self._cliente))
        except HttpError as erro:
            raise ConsultaRecusada(erro.status_code) from None

    def _por_periodo(self, metodo: str, de: date, ate: date, campo: str | None = None) -> list[dict]:
        achados = []
        for inicio, fim in periodos(de, ate, DIAS_POR_PEDIDO):
            resposta = self._consultar(lambda c, i=inicio, f=fim: getattr(c, metodo)(i, f))
            achados += itens(resposta, campo)
        return achados

    def sono(self, de: date, ate: date) -> list[dict]:
        return self._por_periodo("get_daily_sleep_summaries", de, ate)

    def hrv(self, de: date, ate: date) -> list[dict]:
        return self._por_periodo("get_daily_hrv_summaries", de, ate, "hrvSummaries")

    def body_battery(self, de: date, ate: date) -> list[dict]:
        return self._por_periodo("get_daily_body_battery", de, ate)

    def resumos(self, de: date, ate: date) -> list[dict]:
        return self._por_periodo("get_daily_summaries", de, ate, "data")

    def vo2(self, de: date, ate: date) -> list[dict]:
        return self._por_periodo("get_daily_vo2_max", de, ate)

    def atividades(self, de: date, ate: date) -> list[dict]:
        """Todas as modalidades, da mais recente para a mais antiga."""
        achadas: dict = {}
        inicio = 0
        while True:
            pagina = itens(
                self._consultar(
                    lambda c, i=inicio: c.search_activities(
                        start=i, limit=ATIVIDADES_POR_PAGINA, start_date=de, end_date=ate
                    )
                )
            )
            # Uma atividade nova no meio da consulta empurra as outras, e uma delas pode vir duas vezes.
            antes = len(achadas)
            achadas.update({a.get("activityId"): a for a in pagina})
            if len(pagina) < ATIVIDADES_POR_PAGINA or len(achadas) == antes:
                return list(achadas.values())
            inicio += ATIVIDADES_POR_PAGINA

    def arquivo(self, id_atividade: str) -> bytes:
        """O pacote ZIP com o arquivo original do relógio."""
        return self._consultar(lambda c: c.download_activity(id_atividade))


@contextmanager
def abrir(s: Session, chave: str) -> Iterator[Garmin]:
    """Conecta e anota se a chave foi aceita, para o painel avisar a pessoa."""
    try:
        with Garmin(chave) as g:
            registrar_resposta(s, chave, recusada=False)
            yield g
    except ChaveRecusada:
        registrar_resposta(s, chave, recusada=True)
        raise
