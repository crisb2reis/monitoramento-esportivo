"""Regras de data. Único lugar que transforma um instante em dia."""

from datetime import UTC, date, datetime, timedelta, timezone, tzinfo

from .config import config


def dia_local(momento: datetime, fuso: tzinfo | None = None) -> date:
    """Dia no relógio de quem viveu o momento.

    Sem fuso no valor, ele já é horário local e o dia não muda. Com fuso no valor, usa o fuso do lugar,
    como o da cidade onde a pessoa treinou, ou o FUSO_HORARIO quando o lugar não é conhecido.
    Para o sono, use o momento em que a pessoa acordou.
    """
    return (momento if momento.tzinfo is None else momento.astimezone(fuso or config.fuso_horario)).date()


def hoje() -> date:
    return dia_local(datetime.now(UTC))


def relogio_local(instante: datetime, desvio_utc_min: int) -> datetime:
    """O que o relógio marcava no lugar, a partir do instante e do desvio guardados no banco."""
    return instante.astimezone(timezone(timedelta(minutes=desvio_utc_min)))
