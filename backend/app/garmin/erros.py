"""Falhas do Garmin, uma por tipo de reação. As mensagens nunca trazem a resposta original nem a chave."""


class ErroDoGarmin(Exception):
    padrao = "o Garmin respondeu com erro"

    def __init__(self, mensagem: str | None = None) -> None:
        super().__init__(mensagem or self.padrao)


class ChaveRecusada(ErroDoGarmin):
    """A chave está errada, venceu ou foi removida lá. Só a pessoa resolve, com uma chave nova."""

    padrao = "o Garmin recusou a chave. Confira se ela está correta e dentro da validade"


class LimiteAtingido(ErroDoGarmin):
    """Parar agora e voltar mais tarde. Insistir só prolonga o bloqueio."""

    padrao = "o Garmin pediu para reduzir o ritmo. Espere alguns minutos e tente de novo"


class GarminIndisponivel(ErroDoGarmin):
    """O Garmin não respondeu como esperado. A chave pode estar certa."""

    padrao = "o Garmin está fora do ar ou demorou para responder. Tente de novo mais tarde"


class FormatoInesperado(ErroDoGarmin):
    """A resposta mudou ou veio diferente da documentação. O valor não entra na mensagem."""

    padrao = "o Garmin respondeu em um formato que o painel não conhece"


class ConsultaRecusada(ErroDoGarmin):
    """A chave vale, mas esta consulta não foi aceita. As outras podem continuar."""

    def __init__(self, codigo: int | None = None) -> None:
        self.codigo = codigo
        detalhe = f" (código {codigo})" if codigo else ""
        super().__init__(f"o Garmin não aceitou esta consulta{detalhe}")
