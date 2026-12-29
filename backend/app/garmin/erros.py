"""Falhas do Garmin, uma por tipo de reação. As mensagens nunca trazem a resposta original nem a chave."""


class ErroDoGarmin(Exception):
    pass


class ChaveRecusada(ErroDoGarmin):
    """Só a pessoa resolve, com uma chave nova."""

    def __init__(self) -> None:
        super().__init__("O Garmin recusou a chave. Confira se ela está correta e dentro da validade.")


class LimiteAtingido(ErroDoGarmin):
    """Parar agora e voltar mais tarde. Insistir só prolonga o bloqueio."""

    def __init__(self) -> None:
        super().__init__("O Garmin pediu para reduzir o ritmo. Espere alguns minutos e tente de novo.")


class GarminIndisponivel(ErroDoGarmin):
    """Passageiro: as novas tentativas já foram feitas."""

    def __init__(self) -> None:
        super().__init__("O Garmin está fora do ar ou demorou para responder. Tente de novo mais tarde.")


class FormatoInesperado(ErroDoGarmin):
    """A resposta mudou ou veio diferente da documentação. O valor não entra na mensagem."""

    def __init__(self) -> None:
        super().__init__("O Garmin respondeu em um formato que o painel não conhece.")


class ConsultaRecusada(ErroDoGarmin):
    """A chave vale, mas esta consulta não foi aceita. As outras podem continuar."""

    def __init__(self, codigo: int | None = None) -> None:
        detalhe = f" (código {codigo})" if codigo else ""
        super().__init__(f"O Garmin não aceitou esta consulta{detalhe}.")
