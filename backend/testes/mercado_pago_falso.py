"""Mercado Pago de mentira: cria e devolve ordens, e assina os avisos."""

import hashlib
import hmac
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from pydantic import SecretStr

from app.config import config

TOKEN = "token-do-mercado-pago"
SEGREDO = "segredo-dos-avisos"


class MercadoFalso:
    def __init__(self) -> None:
        self.ordens: dict[str, dict] = {}
        self.pedidos: list[tuple[str, dict | None]] = []
        self.chaves: list[str | None] = []
        # Trocam a resposta inteira
        self.codigo = 0
        self.corpo = "{}"

    def mudar(self, ordem: str, status: str, **outros) -> None:
        self.ordens[ordem] |= {"status": status} | outros

    def responder(self, metodo: str, caminho: str, corpo: dict | None) -> tuple[int, str]:
        if self.codigo:
            return self.codigo, self.corpo
        if metodo == "POST":
            numero = f"ORD{len(self.ordens) + 1:03d}ABC"
            self.ordens[numero] = corpo | {
                "id": numero,
                "status": "created",
                "checkout_url": f"https://pagar.invalid/{numero}",
            }
            return 201, json.dumps(self.ordens[numero])
        ordem = self.ordens.get(caminho.removeprefix("/v1/orders/"))
        return (200, json.dumps(ordem)) if ordem else (404, "{}")

    def assinar(self, ordem: str, pedido: str = "pedido-1", segredo: str = SEGREDO) -> dict:
        texto = f"id:{ordem.lower()};request-id:{pedido};ts:1798629425;"
        v1 = hmac.new(segredo.encode(), texto.encode(), hashlib.sha256).hexdigest()
        return {"ordem": ordem, "pedido": pedido, "assinatura": f"ts=1798629425,v1={v1}"}


@pytest.fixture
def mercado(monkeypatch):
    falso = MercadoFalso()

    class Atendente(BaseHTTPRequestHandler):
        def atender(self):
            tamanho = int(self.headers.get("Content-Length") or 0)
            corpo = json.loads(self.rfile.read(tamanho)) if tamanho else None
            falso.pedidos.append((f"{self.command} {self.path}", corpo))
            falso.chaves.append(self.headers.get("X-Idempotency-Key"))
            certo = self.headers["Authorization"] == f"Bearer {TOKEN}"
            codigo, resposta = falso.responder(self.command, self.path, corpo) if certo else (401, "{}")
            self.send_response(codigo)
            self.end_headers()
            self.wfile.write(resposta.encode())

        do_GET = do_POST = atender

        def log_message(self, *_):
            pass

    http = HTTPServer(("127.0.0.1", 0), Atendente)
    threading.Thread(target=http.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    monkeypatch.setattr(config, "mercado_pago_url", f"http://127.0.0.1:{http.server_port}")
    monkeypatch.setattr(config, "mercado_pago_access_token", SecretStr(TOKEN))
    monkeypatch.setattr(config, "mercado_pago_assinatura_secreta", SecretStr(SEGREDO))
    yield falso
    http.shutdown()
    http.server_close()
