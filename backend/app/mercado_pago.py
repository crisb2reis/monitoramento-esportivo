"""Único lugar que conhece a API do Mercado Pago (Checkout Pro com Orders).

A pessoa paga na página do Mercado Pago. O painel nunca vê o cartão, e não manda para lá nenhum dado dela.
https://www.mercadopago.com.br/developers/pt/docs/checkout-pro-orders/overview
"""

import hashlib
import hmac
import logging
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

import requests

from .config import config

registro = logging.getLogger(__name__)

TEMPO_MAXIMO_S = 6
SITUACOES = {
    "processed": "pago",
    "refunded": "estornado",
    "charged_back": "estornado",
    "canceled": "cancelado",
    "expired": "cancelado",
    "failed": "cancelado",
}


class SemResposta(Exception):
    """O Mercado Pago não respondeu, recusou o pedido ou respondeu algo inesperado."""


class OrdemSumida(SemResposta):
    """O Mercado Pago respondeu que a ordem não existe."""


@dataclass(frozen=True)
class Ordem:
    referencia: str
    centavos: int
    situacao: str


def _pedir(metodo: str, caminho: str, corpo: dict | None = None, chave: str | None = None) -> dict:
    cabecalhos = {"Authorization": f"Bearer {config.mercado_pago_access_token.get_secret_value()}"}
    if chave:
        # Repetir o mesmo pedido não cria outra cobrança.
        cabecalhos["X-Idempotency-Key"] = chave
    try:
        r = requests.request(
            metodo,
            config.mercado_pago_url + caminho,
            json=corpo,
            headers=cabecalhos,
            timeout=TEMPO_MAXIMO_S,
            allow_redirects=False,
        )
        dados = r.json() if r.ok else None
    except requests.RequestException as erro:
        registro.warning("O Mercado Pago não respondeu (%s)", type(erro).__name__)
        raise SemResposta from None
    if r.status_code == 404:
        raise OrdemSumida
    if not isinstance(dados, dict):
        registro.warning("O Mercado Pago respondeu %s", r.status_code)
        raise SemResposta
    return dados


def criar_ordem(referencia: str, titulo: str, centavos: int) -> tuple[str, str]:
    """Devolve o número da ordem e o endereço em que a pessoa paga, por Pix ou cartão de crédito."""
    valor = f"{centavos // 100}.{centavos % 100:02d}"
    corpo = {
        "type": "online",
        "processing_mode": "manual",
        "external_reference": referencia,
        "total_amount": valor,
        "description": titulo,
        "expiration_time": "P1D",
        "items": [{"title": titulo, "quantity": 1, "unit_price": valor}],
        "config": {"payment_method": {"not_allowed_types": ["ticket", "debit_card"], "max_installments": 1}},
    }
    if config.endereco_do_painel.startswith("https://"):
        volta = config.endereco_do_painel.rstrip("/") + "/assinatura"
        corpo["config"]["online"] = {
            "success_url": volta,
            "failure_url": volta,
            "pending_url": volta,
            "auto_return": "approved",
        }
    dados = _pedir("POST", "/v1/orders", corpo, chave=referencia)
    ordem, endereco = dados.get("id"), dados.get("checkout_url")
    if not isinstance(ordem, str) or not isinstance(endereco, str) or not endereco.startswith("http"):
        registro.warning("O Mercado Pago criou uma ordem sem número ou sem endereço")
        raise SemResposta
    return ordem, endereco


def ler_ordem(ordem: str) -> Ordem:
    dados = _pedir("GET", f"/v1/orders/{ordem}")
    try:
        centavos = int(Decimal(dados["total_amount"]) * 100)
        return Ordem(
            str(dados["external_reference"]), centavos, SITUACOES.get(str(dados["status"]), "pendente")
        )
    except (KeyError, TypeError, ValueError, InvalidOperation, OverflowError):
        registro.warning("O Mercado Pago devolveu uma ordem incompleta")
        raise SemResposta from None


def aviso_e_verdadeiro(assinatura: str, ordem: str, pedido: str) -> bool:
    """Confere a assinatura do cabeçalho x-signature, feita com a chave secreta dos avisos."""
    partes = dict(re.findall(r"(\w+)\s*=\s*([^\s,]+)", assinatura))
    ts, recebida = partes.get("ts", ""), partes.get("v1", "")
    segredo = config.mercado_pago_assinatura_secreta.get_secret_value().encode()

    def certa(numero: str) -> bool:
        texto = f"id:{numero};" + (f"request-id:{pedido};" if pedido else "") + f"ts:{ts};"
        esperada = hmac.new(segredo, texto.encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(esperada.encode(), recebida.encode())

    # A documentação manda usar o número em minúsculas. A biblioteca oficial usa como ele chegou.
    return bool(segredo and ts and recebida) and (certa(ordem.lower()) or certa(ordem))
