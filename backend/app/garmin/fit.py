"""Lê o arquivo FIT de uma atividade: resumo, voltas, zonas, percurso, leituras e trechos por distância."""

import math
from bisect import bisect_left
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from io import BytesIO
from itertools import accumulate
from typing import Any
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from garmin_fit_sdk import Decoder, Stream

# Dez horas de treino ocupam menos de 5 MB.
TAMANHO_MAXIMO = 20 * 1024 * 1024
KM = 1000
# Pedais a partir desta distância usam trechos de 10 km. Os menores, de 5 km.
PEDAL_LONGO_M = 60_000
# Acima disso, em metros por segundo, a distância é falha do sensor.
VELOCIDADE_MAXIMA = 40
# Nenhuma corrida tem um quilômetro abaixo disso, em segundos.
RITMO_MINIMO_S = 100
# Nenhum treino dura mais que isso, em segundos. É o relógio que mudou de data no meio.
DURACAO_MAXIMA_S = 48 * 3600
# O FIT divide a volta inteira da Terra em 2^32 semicírculos.
GRAUS_POR_SEMICIRCULO = 180 / 2**31
METROS_POR_GRAU = 111_320
# O bastante para um mapa do tamanho da tela
PONTOS_DO_PERCURSO = 1000
# O maior que cabe nas colunas do banco
MAIOR_INTEIRO = 2**31 - 1
# O FIT conta os segundos a partir daqui.
COMECO_DO_FIT = datetime(1989, 12, 31, tzinfo=UTC)


class ArquivoInvalido(Exception):
    """A mensagem não traz nada do conteúdo."""


@dataclass(frozen=True)
class Ponto:
    # Segundos de atividade, sem contar as pausas
    segundo: float
    distancia_m: float
    potencia: int | None
    # Segundos desde o começo, com as pausas
    relogio: float = 0.0


@dataclass(frozen=True)
class Leitura:
    """Um registro do relógio. O que falta ou é impossível fica vazio."""

    # Segundos de atividade, sem contar as pausas
    segundo: float
    fc: float | None = None
    # Voltas por minuto de uma perna só, também na corrida
    cadencia: float | None = None
    altitude_m: float | None = None
    potencia: float | None = None
    velocidade_m_s: float | None = None


@dataclass(frozen=True)
class Arquivo:
    voltas: list[dict]
    zonas_s: list[int] | None
    pontos: list[Ponto]
    # Segundos desde o começo, com as pausas, e watts. Existe mesmo sem distância, como no rolo
    potencias: list[tuple[float, int | None]]
    # Latitude e longitude em graus. Vazio sem GPS, como na esteira
    percurso: list[tuple[float, float]]
    # O que o arquivo é: activity, course, workout...
    tipo: str | None
    # O resumo do treino. Vazio quando o arquivo não tem exatamente um, como no triatlo
    sessao: dict
    # Minutos a somar ao UTC para chegar ao relógio do lugar
    desvio_utc_min: int | None
    # Falso quando a leitura parou antes do fim ou a soma de verificação não confere
    integro: bool
    leituras: list[Leitura]


def abrir_zip(conteudo: bytes) -> bytes:
    try:
        with ZipFile(BytesIO(conteudo)) as pacote:
            fits = [i for i in pacote.infolist() if i.filename.lower().endswith(".fit")]
            if not fits:
                raise ArquivoInvalido("O pacote não tem um arquivo FIT")
            if fits[0].file_size > TAMANHO_MAXIMO:
                raise ArquivoInvalido("O arquivo é grande demais")
            # Só estes dois param de descompactar no ponto pedido. O tamanho escrito no pacote pode mentir.
            if fits[0].compress_type not in (ZIP_STORED, ZIP_DEFLATED):
                raise ArquivoInvalido("O pacote usa uma compressão desconhecida")
            with pacote.open(fits[0]) as arquivo:
                conteudo = arquivo.read(TAMANHO_MAXIMO + 1)
            if len(conteudo) > TAMANHO_MAXIMO:
                raise ArquivoInvalido("O arquivo é grande demais")
            return conteudo
    except ArquivoInvalido:
        raise
    except Exception:
        # Um pacote corrompido falha de muitas formas: zlib, senha, método desconhecido.
        raise ArquivoInvalido("O pacote baixado não pôde ser aberto") from None


def _numero(valor: Any) -> float | None:
    """Um arquivo corrompido pode trazer listas, textos ou infinito no lugar de números comuns."""
    # A comparação também recusa o "não é um número" (NaN).
    return valor if isinstance(valor, int | float) and abs(valor) <= MAIOR_INTEIRO else None


def dentro(valor: Any, minimo: float, maximo: float) -> float | None:
    """O número, se for possível. Um sensor com falha manda valores absurdos."""
    numero = _numero(valor)
    return numero if numero is not None and minimo <= numero <= maximo else None


def _pausas(eventos: list[dict]) -> list[tuple[datetime, datetime]]:
    pausas, parou = [], None
    for e in eventos:
        if e.get("event") != "timer" or not e.get("timestamp"):
            continue
        if str(e.get("event_type")).startswith("stop"):
            parou = parou or e["timestamp"]
        elif e.get("event_type") == "start" and parou:
            pausas.append((parou, e["timestamp"]))
            parou = None
    return pausas


def _tempo_parado(pausas: list[tuple[datetime, datetime]], comeco: datetime) -> Callable[[datetime], float]:
    """Devolve a função que diz quantos segundos de pausa houve até um instante. As pausas não se cruzam."""
    trechos = sorted(((max(de, comeco), fim) for de, fim in pausas if fim > max(de, comeco)))
    inicios = [de for de, _ in trechos]
    soma = [0.0, *accumulate((fim - de).total_seconds() for de, fim in trechos)]

    def ate(agora: datetime) -> float:
        i = bisect_left(inicios, agora)
        if i == 0:
            return 0.0
        de, fim = trechos[i - 1]
        return soma[i - 1] + (min(fim, agora) - de).total_seconds()

    return ate


def _leituras(registros: list[dict], eventos: list[dict]) -> list[Leitura]:
    com_hora = [r for r in registros if r.get("timestamp")]
    if not com_hora:
        return []
    comeco = com_hora[0]["timestamp"]
    tempo_parado = _tempo_parado(_pausas(eventos), comeco)
    leituras: list[Leitura] = []
    for r in com_hora:
        agora = r["timestamp"]
        segundo = (agora - comeco).total_seconds() - tempo_parado(agora)
        # Durante a pausa, o tempo não anda, e o registro não faz parte do treino.
        if leituras and segundo <= leituras[-1].segundo:
            continue
        leituras.append(
            Leitura(
                segundo=segundo,
                fc=dentro(r.get("heart_rate"), 30, 240),
                cadencia=_cadencia(r.get("cadence"), r.get("fractional_cadence")),
                altitude_m=dentro(r.get("enhanced_altitude", r.get("altitude")), -450, 9000),
                potencia=dentro(r.get("power"), 0, 2500),
                velocidade_m_s=dentro(r.get("enhanced_speed", r.get("speed")), 0, VELOCIDADE_MAXIMA),
            )
        )
    # Um salto no relógio deixaria o treino inteiro espremido em um ponto da curva.
    return leituras if leituras[-1].segundo <= DURACAO_MAXIMA_S else []


def _pontos(registros: list[dict], eventos: list[dict]) -> list[Ponto]:
    com_hora = [r for r in registros if r.get("timestamp")]
    if not com_hora:
        return []
    comeco = com_hora[0]["timestamp"]
    tempo_parado = _tempo_parado(_pausas(eventos), comeco)
    # A distância pode demorar a aparecer, mas o tempo conta desde o começo.
    pontos = [Ponto(0.0, 0.0, None)]
    for r in com_hora:
        distancia = _numero(r.get("distance"))
        if distancia is None:
            continue
        agora = r["timestamp"]
        relogio = (agora - comeco).total_seconds()
        ponto = Ponto(relogio - tempo_parado(agora), distancia, _numero(r.get("power")), relogio)
        tempo, avanco = ponto.segundo - pontos[-1].segundo, ponto.distancia_m - pontos[-1].distancia_m
        # Um registro no mesmo segundo do anterior ainda pode avançar um pouco.
        if tempo >= 0 and 0 <= avanco <= VELOCIDADE_MAXIMA * max(tempo, 1):
            pontos.append(ponto)
        elif len(pontos) == 1:
            # O começo não foi registrado, então nenhum trecho ficaria no lugar certo.
            return []
    return pontos if len(pontos) > 1 else []


def _potencias(registros: list[dict]) -> list[tuple[float, int | None]]:
    serie: list[tuple[float, int | None]] = []
    com_hora = [r for r in registros if r.get("timestamp")]
    for r in com_hora:
        segundo = (r["timestamp"] - com_hora[0]["timestamp"]).total_seconds()
        if not serie or segundo > serie[-1][0]:
            serie.append((segundo, _numero(r.get("power"))))
    return serie


def metros_entre(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Trata a Terra como plana, o que basta entre pontos vizinhos."""
    norte = (b[0] - a[0]) * METROS_POR_GRAU
    leste = (b[1] - a[1]) * METROS_POR_GRAU * math.cos(math.radians(a[0]))
    return math.hypot(norte, leste)


def _sem_saltos(registros: list[dict]) -> list[tuple[float, float]]:
    """Um salto impossível separa a linha em partes. As pequenas são falhas do GPS, como o ponto antigo
    que o relógio mostra antes de achar o sinal."""
    partes, anterior = [], None
    for r in registros:
        lat, lon, agora = _numero(r.get("position_lat")), _numero(r.get("position_long")), r.get("timestamp")
        # Zero nos dois, no meio do oceano, também é falta de sinal.
        if lat is None or lon is None or not agora or not (lat or lon):
            continue
        ponto = (lat * GRAUS_POR_SEMICIRCULO, lon * GRAUS_POR_SEMICIRCULO)
        # O mapa não chega aos polos.
        if abs(ponto[0]) > 85:
            continue
        if anterior:
            tempo = max((agora - anterior).total_seconds(), 1)
            salto = metros_entre(partes[-1][-1], ponto) > VELOCIDADE_MAXIMA * tempo
        if not anterior or salto:
            partes.append([])
        partes[-1].append(ponto)
        anterior = agora
    # Com muitos saltos, todas as partes são pequenas, e as maiores continuam valendo.
    tamanhos = [len(parte) for parte in partes]
    minimo = min(sum(tamanhos) / 20, max(tamanhos, default=0) / 2)
    return [p for parte in partes if len(parte) >= minimo for p in parte]


def reduzir(pontos: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Guarda um ponto a cada tantos metros. Cinco casas decimais são cerca de 1 metro."""
    total = sum(metros_entre(a, b) for a, b in zip(pontos, pontos[1:], strict=False))
    passo = max(5, total / PONTOS_DO_PERCURSO)
    guardados = pontos[:1]
    for p in pontos[1:]:
        if metros_entre(guardados[-1], p) >= passo:
            guardados.append(p)
    if len(guardados) < 2:
        return []
    # A linha acaba onde o treino acabou, mesmo que falte menos de um passo.
    if guardados[-1] != pontos[-1]:
        guardados.append(pontos[-1])
    return [(round(lat, 5), round(lon, 5)) for lat, lon in guardados]


def _zonas(mensagens: list[dict]) -> list[int] | None:
    for m in mensagens:
        tempos = m.get("time_in_hr_zone")
        # A primeira posição é o tempo abaixo da Z1, e a última, acima da Z5.
        if m.get("reference_mesg") == "session" and isinstance(tempos, list) and len(tempos) >= 6:
            if any(_numero(t) is None for t in tempos):
                return None
            zonas = tempos[1:6]
            zonas[4] += sum(tempos[6:])
            if any(z < 0 or z > MAIOR_INTEIRO for z in zonas):
                return None
            return [round(z) for z in zonas] if any(zonas) else None
    return None


def _desvio(mensagens: list[dict]) -> int | None:
    """O arquivo traz o mesmo instante nas duas formas: em UTC e no relógio do lugar."""
    for m in mensagens:
        utc, local = m.get("timestamp"), _numero(m.get("local_timestamp"))
        if isinstance(utc, datetime) and local is not None:
            # Os fusos são múltiplos de 15 minutos. O resto é atraso entre os dois relógios.
            minutos = round((local - (utc - COMECO_DO_FIT).total_seconds()) / 900) * 15
            return minutos if -12 * 60 <= minutos <= 14 * 60 else None
    return None


def _cadencia(valor: Any, fracao: Any) -> float | None:
    """O FIT guarda a parte inteira e a fração em campos separados."""
    inteira = dentro(valor, 0, 250)
    return None if inteira is None else inteira + (dentro(fracao, 0, 1) or 0)


def _volta(numero: int, v: dict) -> dict | None:
    distancia, duracao = _numero(v.get("total_distance")), _numero(v.get("total_timer_time"))
    if distancia is None or duracao is None:
        return None
    return {
        "numero": numero,
        "distancia_m": round(distancia),
        "duracao_s": round(duracao),
        "fc_media": _numero(v.get("avg_heart_rate")),
        "potencia_media": _numero(v.get("avg_power")),
        "fc_maxima": dentro(v.get("max_heart_rate"), 30, 240),
        # De uma perna só. metricas.voltas passa para passos na corrida.
        "cadencia_media": _cadencia(v.get("avg_cadence"), v.get("avg_fractional_cadence")),
        "subida_m": dentro(v.get("total_ascent"), 0, 20_000),
    }


def _soma_confere(conteudo: bytes) -> bool:
    return Decoder(Stream.from_byte_array(bytearray(conteudo))).check_integrity()


def ler(conteudo: bytes) -> Arquivo:
    try:
        decodificador = Decoder(Stream.from_byte_array(bytearray(conteudo)))
        if not decodificador.is_fit():
            raise ArquivoInvalido("O arquivo da atividade não é um FIT")
        # Um arquivo cortado ainda pode trazer dados bons antes do erro.
        m, erros = decodificador.read()
        voltas = (_volta(i, v) for i, v in enumerate(m.get("lap_mesgs", []), 1))
        sessoes = m.get("session_mesgs", [])
        return Arquivo(
            voltas=[v for v in voltas if v],
            zonas_s=_zonas(m.get("time_in_zone_mesgs", [])),
            pontos=_pontos(m.get("record_mesgs", []), m.get("event_mesgs", [])),
            potencias=_potencias(m.get("record_mesgs", [])),
            percurso=reduzir(_sem_saltos(m.get("record_mesgs", []))),
            tipo=next((x.get("type") for x in m.get("file_id_mesgs", [])), None),
            sessao=sessoes[0] if len(sessoes) == 1 else {},
            desvio_utc_min=_desvio(m.get("activity_mesgs", [])),
            # Juntar a FC da cinta pode falhar depois de tudo lido. Aí a soma de verificação ainda confere.
            integro=not erros or _soma_confere(conteudo),
            leituras=_leituras(m.get("record_mesgs", []), m.get("event_mesgs", [])),
        )
    except ArquivoInvalido:
        raise
    except Exception:
        raise ArquivoInvalido("O arquivo da atividade está corrompido") from None


def ritmo_por_km(pontos: list[Ponto]) -> list[int]:
    """Segundos em cada quilômetro completo. O trecho final incompleto fica de fora."""
    marcas = [0.0]
    for a, b in zip(pontos, pontos[1:], strict=False):
        while b.distancia_m >= len(marcas) * KM:
            falta = (len(marcas) * KM - a.distancia_m) / (b.distancia_m - a.distancia_m)
            marcas.append(a.segundo + falta * (b.segundo - a.segundo))
    ritmos = [round(fim - inicio) for inicio, fim in zip(marcas, marcas[1:], strict=False)]
    # Um quilômetro impossível indica distância errada, e os vizinhos também não seriam confiáveis.
    return ritmos if all(r >= RITMO_MINIMO_S for r in ritmos) else []


def potencia_por_trecho(pontos: list[Ponto], trecho_m: int) -> list[int]:
    """Potência média em cada trecho completo, ponderada pelo tempo. Vazio sem medidor de potência."""
    if not pontos or all(p.potencia is None for p in pontos):
        return []
    completos = int(pontos[-1].distancia_m // trecho_m)
    trabalho, tempo = [0.0] * completos, [0.0] * completos
    for a, b in zip(pontos, pontos[1:], strict=False):
        i = int(b.distancia_m // trecho_m)
        if i < completos and b.potencia is not None:
            trabalho[i] += b.potencia * (b.segundo - a.segundo)
            tempo[i] += b.segundo - a.segundo
    # Um trecho inteiro sem leitura deslocaria os seguintes, então a série acaba antes dele.
    medias = []
    for j, t in zip(trabalho, tempo, strict=True):
        if not t:
            break
        medias.append(round(j / t))
    return medias


def trechos(modalidade: str, pontos: list[Ponto]) -> dict:
    """As colunas trecho_m e trechos, vazias quando o arquivo não permite calcular."""
    if modalidade == "corrida":
        tamanho, valores = KM, ritmo_por_km(pontos)
    else:
        tamanho = 10_000 if pontos and pontos[-1].distancia_m >= PEDAL_LONGO_M else 5_000
        valores = potencia_por_trecho(pontos, tamanho)
    return {"trecho_m": tamanho, "trechos": valores} if valores else {"trecho_m": None, "trechos": None}
