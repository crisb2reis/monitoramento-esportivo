"""Registros dos processos em segundo plano: uma linha de JSON por evento, sem segredos nem dados de saúde."""

import json
import logging
from contextvars import ContextVar
from datetime import UTC, datetime

# Número da sincronização em curso, para juntar as linhas de uma mesma execução
execucao: ContextVar[int | None] = ContextVar("execucao", default=None)


class LinhaDeJson(logging.Formatter):
    def format(self, evento: logging.LogRecord) -> str:
        linha = {
            "quando": datetime.fromtimestamp(evento.created, UTC).isoformat(timespec="milliseconds"),
            "nivel": evento.levelname,
            "origem": evento.name,
            "execucao": execucao.get(),
            "mensagem": evento.getMessage(),
        }
        # Só o tipo do erro: o texto dele poderia trazer dados.
        if evento.exc_info and evento.exc_info[0]:
            linha["erro"] = evento.exc_info[0].__name__
        return json.dumps({k: v for k, v in linha.items() if v is not None}, ensure_ascii=False)


def configurar() -> None:
    saida = logging.StreamHandler()
    saida.setFormatter(LinhaDeJson())
    # O nível INFO fica só para o painel: o cliente do Garmin registraria os endereços consultados.
    logging.basicConfig(level=logging.WARNING, handlers=[saida], force=True)
    logging.getLogger("app").setLevel(logging.INFO)
