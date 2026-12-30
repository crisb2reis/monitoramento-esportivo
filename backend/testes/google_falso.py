"""Google de mentira: só a troca do código pelo token de identidade."""

import base64
import hashlib
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, parse_qsl, urlsplit

import pytest

from app.config import config


def b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).decode().rstrip("=")


def montar_token(dados: dict) -> str:
    return f"{b64(b'{}')}.{b64(json.dumps(dados).encode())}.{b64(b'assinatura')}"


class GoogleFalso:
    def __init__(self) -> None:
        # Mudanças no token de identidade. None tira o campo.
        self.mudar: dict = {}
        # Trocam a resposta inteira
        self.codigo_http = 200
        self.corpo: str | None = None
        self.codigos: dict[str, dict] = {}
        self.proximo = 0
        self.pedidos: list[dict] = []

    def aceitar(self, endereco: str, sub: str) -> dict[str, str]:
        """A pessoa escolheu a conta. Devolve o que o navegador leva de volta ao painel."""
        ida = dict(parse_qsl(urlsplit(endereco).query))
        codigo = f"codigo-{self.proximo}"
        self.proximo += 1
        self.codigos[codigo] = ida | {"sub": sub}
        return {"state": ida["state"], "codigo": codigo}

    def trocar(self, pedido: dict) -> tuple[int, str]:
        self.pedidos.append(pedido)
        if self.corpo is not None:
            return self.codigo_http, self.corpo
        if pedido["client_secret"] != "segredo-de-teste":
            return 401, '{"error": "invalid_client"}'
        # Cada código vale uma vez.
        ida = self.codigos.pop(pedido["code"], None)
        desafio = b64(hashlib.sha256(pedido["code_verifier"].encode()).digest())
        if (
            ida is None
            or ida["code_challenge"] != desafio
            or any(ida[c] != pedido[c] for c in ("client_id", "redirect_uri"))
        ):
            return 400, '{"error": "invalid_grant"}'
        dados = {
            "iss": "https://accounts.google.com",
            "aud": ida["client_id"],
            "azp": ida["client_id"],
            "exp": int(time.time()) + 3600,
            "nonce": ida["nonce"],
            "sub": ida["sub"],
            "email": f"{ida['sub']}@exemplo.invalid",
            "email_verified": True,
        } | self.mudar
        token = montar_token({k: v for k, v in dados.items() if v is not None})
        return 200, json.dumps({"id_token": token, "access_token": "token-de-acesso"})


@pytest.fixture
def google(monkeypatch):
    falso = GoogleFalso()

    class Atendente(BaseHTTPRequestHandler):
        def do_POST(self):
            corpo = self.rfile.read(int(self.headers["Content-Length"])).decode()
            codigo, resposta = falso.trocar({k: v[0] for k, v in parse_qs(corpo).items()})
            self.send_response(codigo)
            self.end_headers()
            self.wfile.write(resposta.encode())

        def log_message(self, *_):
            pass

    http = HTTPServer(("127.0.0.1", 0), Atendente)
    threading.Thread(target=http.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    monkeypatch.setattr(config, "google_url_do_token", f"http://127.0.0.1:{http.server_port}/token")
    yield falso
    http.shutdown()
    http.server_close()


def entrar_com_google(cliente, google: GoogleFalso, sub: str = "sub-1", **mudancas):
    """O caminho inteiro, do botão até a volta ao painel."""
    ida = cliente.post("/api/google/inicio").json()
    volta = {"pedido": ida["pedido"]} | google.aceitar(ida["endereco"], sub) | mudancas
    return cliente.post("/api/google/entrada", json=volta)
