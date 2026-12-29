"""Converte as respostas do Garmin para as colunas do banco. Campo ausente vira None, nunca zero.

Os nomes dos campos seguem a documentação oficial da API Personal. O comando app.garmin.campos
confere quais deles existem na conta da pessoa.
"""

from datetime import UTC, date, datetime, timedelta

ORIGEM = "garmin"
CORRIDA, PEDAL = 1, 2  # Tipos principais de atividade no Garmin
FASES = {
    "profundo": "deepSleepSeconds",
    "leve": "lightSleepSeconds",
    "rem": "remSleepSeconds",
    "acordado": "awakeSleepSeconds",
}
# Uma leitura de Body Battery vale como "ao acordar" se estiver a até este tempo do fim do sono.
PERTO_DE_ACORDAR = timedelta(minutes=30)


def caminho(dados: dict | None, *nomes: str):
    """Valor aninhado, ou None se qualquer parte faltar."""
    for nome in nomes:
        if not isinstance(dados, dict):
            return None
        dados = dados.get(nome)
    return dados


def inteiro(valor) -> int | None:
    # O Garmin usa números negativos, como -1 e -2, para dizer que não mediu.
    return None if valor is None or valor < 0 else round(valor)


def dia(texto: str | None) -> date | None:
    return date.fromisoformat(texto[:10]) if texto else None


def momento(valor: str | int | float | None) -> datetime | None:
    """Aceita milissegundos ou texto. Sem fuso escrito, trata como UTC."""
    if valor is None:
        return None
    if isinstance(valor, int | float):
        return datetime.fromtimestamp(valor / 1000, UTC)
    lido = datetime.fromisoformat(valor)
    return lido.replace(tzinfo=UTC) if lido.tzinfo is None else lido.astimezone(UTC)


def horario(gmt, local) -> tuple[datetime | None, int | None]:
    """O instante em UTC e os minutos que o relógio do lugar estava adiantado em relação a ele."""
    instante, relogio = momento(gmt), momento(local)
    if instante is None or relogio is None:
        return None, None
    return instante, round((relogio - instante).total_seconds() / 60)


def noite(d: dict) -> dict | None:
    """None quando não houve registro de sono no dia."""
    fim, desvio = horario(d.get("sleepEndTimestampGMT"), d.get("sleepEndTimestampLocal"))
    duracao = inteiro(d.get("sleepTimeSeconds"))
    # A noite fica na data em que a pessoa acordou, mesmo que o Garmin a guarde em outra.
    data = (fim + timedelta(minutes=desvio)).date() if fim else dia(d.get("calendarDate"))
    if data is None or (duracao is None and fim is None):
        return None
    inicio = momento(d.get("sleepStartTimestampGMT")) if fim else None
    segundos = {fase: inteiro(d.get(campo)) for fase, campo in FASES.items()}
    return {
        "data": data,
        "origem": ORIGEM,
        "duracao_s": duracao,
        "pontuacao": inteiro(caminho(d, "sleepScores", "overall", "value")),
        "inicio": inicio,
        "fim": fim,
        "desvio_utc_min": desvio,
        # A API entrega só o total de cada fase, sem a ordem em que aconteceram.
        "fases": [{"fase": f, "segundos": s, "total": True} for f, s in segundos.items() if s is not None]
        or None,
    }


def hrv(d: dict) -> dict | None:
    data, media = dia(d.get("calendarDate")), inteiro(d.get("lastNightAvg"))
    if data is None or media is None:
        return None
    return {
        "data": data,
        "origem": ORIGEM,
        "media_ms": media,
        "faixa_min": inteiro(caminho(d, "baseline", "balancedLow")),
        "faixa_max": inteiro(caminho(d, "baseline", "balancedUpper")),
    }


def leituras_de_body_battery(relatorio: dict) -> list[tuple[datetime, int]]:
    """As colunas de cada leitura vêm descritas na própria resposta, porque a ordem pode mudar."""
    colunas = {
        c.get("bodyBatteryValueDescriptorKey"): c.get("bodyBatteryValueDescriptorIndex")
        for c in relatorio.get("bodyBatteryValueDescriptorDTOList") or []
    }
    quando, quanto = colunas.get("timestamp"), colunas.get("bodyBatteryLevel")
    if quando is None or quanto is None:
        return []
    linhas = relatorio.get("bodyBatteryValuesArray") or []
    return [
        (momento(x[quando]), nivel)
        for x in linhas
        if len(x) > max(quando, quanto)
        and x[quando] is not None
        and (nivel := inteiro(x[quanto])) is not None
    ]


def body_battery_ao_acordar(leituras: list[tuple[datetime, int]], acordou: datetime | None) -> int | None:
    if acordou is None or not leituras:
        return None
    quando, nivel = min(leituras, key=lambda x: abs(x[0] - acordou))
    return nivel if abs(quando - acordou) <= PERTO_DE_ACORDAR else None


def resumo_diario(d: dict) -> dict | None:
    data = dia(d.get("calendarDate"))
    if data is None:
        return None
    return {
        "data": data,
        "origem": ORIGEM,
        "fc_repouso": inteiro(caminho(d, "heartRate", "restingValue")) or None,
    }


def modalidade(tipo: dict | None) -> str | None:
    """Corrida, pedal ou None para os outros esportes, que o painel não acompanha."""
    grupos = {caminho(tipo, "typeId"), caminho(tipo, "parentTypeId")}
    if CORRIDA in grupos:
        return "corrida"
    if PEDAL in grupos:
        return "pedal"
    if caminho(tipo, "parentTypeId") is not None:
        return None
    # Sem o grupo, resta o nome, como trail_running ou indoor_cycling.
    partes = set(str(caminho(tipo, "typeKey") or "").split("_"))
    if partes & {"run", "running"}:
        return "corrida"
    return "pedal" if partes & {"cycling", "biking", "bike", "ride"} else None


def atividade(a: dict) -> dict | None:
    esporte = modalidade(a.get("activityType"))
    inicio, desvio = horario(a.get("startTimeGMT"), a.get("startTimeLocal"))
    data = dia(a.get("startTimeLocal"))
    duracao = inteiro(a.get("duration"))
    if esporte is None or data is None or duracao is None or a.get("activityId") is None:
        return None
    zonas = [inteiro(a.get(f"hrTimeInZone_{z}")) for z in range(1, 6)]
    carga = a.get("activityTrainingLoad")
    return {
        "origem": ORIGEM,
        "id_origem": str(a["activityId"]),
        "inicio": inicio,
        "desvio_utc_min": desvio,
        "data_local": data,
        "modalidade": esporte,
        "nome": (a.get("activityName") or "").strip() or ("Corrida" if esporte == "corrida" else "Pedal"),
        "distancia_m": inteiro(a.get("distance")) or None,
        "duracao_s": duracao,
        "fc_media": inteiro(a.get("averageHR")) or None,
        "carga": None if carga is None or carga < 0 else carga,
        "potencia_media": inteiro(a.get("avgPower")),
        # Com uma zona faltando, as cinco ficam sem dado. O arquivo da atividade pode completar.
        "zonas_s": zonas if None not in zonas and any(zonas) else None,
    }


def vo2(d: dict) -> list[tuple[str, date, float]]:
    """(modalidade, dia, valor) de cada estimativa. O campo generic é o da corrida."""
    achados = []
    for esporte, grupo in (("corrida", "generic"), ("pedal", "cycling")):
        data = dia(caminho(d, grupo, "calendarDate"))
        valor = caminho(d, grupo, "vo2MaxPreciseValue") or caminho(d, grupo, "vo2MaxValue")
        if data and valor and valor > 0:
            achados.append((esporte, data, float(valor)))
    return achados
