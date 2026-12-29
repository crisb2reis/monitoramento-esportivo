"""Lê o arquivo FIT de uma atividade: voltas, zonas, percurso e ritmo ou potência por distância."""

import math
from dataclasses import dataclass
from datetime import UTC, datetime
from io import BytesIO
from typing import Any
from zipfile import ZipFile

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
# O FIT divide a volta inteira da Terra em 2^32 semicírculos.
GRAUS_POR_SEMICIRCULO = 180 / 2**31
METROS_POR_GRAU = 111_320
# O bastante para um mapa do tamanho da tela
PONTOS_DO_PERCURSO = 1000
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


def abrir_zip(conteudo: bytes) -> bytes:
    try:
        with ZipFile(BytesIO(conteudo)) as pacote:
            fits = [i for i in pacote.infolist() if i.filename.lower().endswith(".fit")]
            if not fits:
                raise ArquivoInvalido("O pacote não tem um arquivo FIT")
            if fits[0].file_size > TAMANHO_MAXIMO:
                raise ArquivoInvalido("O arquivo é grande demais")
            return pacote.read(fits[0])
    except ArquivoInvalido:
        raise
    except Exception:
        # Um pacote corrompido falha de muitas formas: zlib, senha, método desconhecido.
        raise ArquivoInvalido("O pacote baixado não pôde ser aberto") from None


def _numero(valor: Any) -> float | None:
    """Um arquivo corrompido pode trazer listas ou textos no lugar de números."""
    return valor if isinstance(valor, int | float) else None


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


def _pontos(registros: list[dict], eventos: list[dict]) -> list[Ponto]:
    com_hora = [r for r in registros if r.get("timestamp")]
    if not com_hora:
        return []
    comeco, pausas = com_hora[0]["timestamp"], _pausas(eventos)
    # A distância pode demorar a aparecer, mas o tempo conta desde o começo.
    pontos = [Ponto(0.0, 0.0, None)]
    for r in com_hora:
        distancia = _numero(r.get("distance"))
        if distancia is None:
            continue
        agora = r["timestamp"]
        parado = sum(max(0.0, (min(fim, agora) - max(de, comeco)).total_seconds()) for de, fim in pausas)
        relogio = (agora - comeco).total_seconds()
        ponto = Ponto(relogio - parado, distancia, _numero(r.get("power")), relogio)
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
    }


def ler(conteudo: bytes) -> Arquivo:
    try:
        decodificador = Decoder(Stream.from_byte_array(bytearray(conteudo)))
        if not decodificador.is_fit():
            raise ArquivoInvalido("O arquivo da atividade não é um FIT")
        # Um arquivo cortado ainda pode trazer dados bons antes do erro.
        m, _ = decodificador.read()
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
