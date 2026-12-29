"""Lê o arquivo FIT de uma atividade: voltas, zonas e o ritmo ou a potência ao longo da distância."""

from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from zipfile import BadZipFile, ZipFile

from garmin_fit_sdk import Decoder, Stream

TAMANHO_MAXIMO = 100 * 1024 * 1024
KM = 1000
# Pedais a partir desta distância usam trechos de 10 km. Os menores, de 5 km.
PEDAL_LONGO_M = 60_000


class ArquivoInvalido(Exception):
    """A mensagem não traz nada do conteúdo."""


@dataclass(frozen=True)
class Ponto:
    # Segundos de atividade, sem contar as pausas
    segundo: float
    distancia_m: float
    potencia: int | None


@dataclass(frozen=True)
class Arquivo:
    voltas: list[dict]
    zonas_s: list[int] | None
    pontos: list[Ponto]


def abrir_zip(conteudo: bytes) -> bytes:
    try:
        with ZipFile(BytesIO(conteudo)) as pacote:
            fits = [i for i in pacote.infolist() if i.filename.lower().endswith(".fit")]
            if not fits:
                raise ArquivoInvalido("O pacote não tem um arquivo FIT")
            if fits[0].file_size > TAMANHO_MAXIMO:
                raise ArquivoInvalido("O arquivo é grande demais")
            return pacote.read(fits[0])
    except BadZipFile:
        raise ArquivoInvalido("O pacote baixado não pôde ser aberto") from None


def _pausas(eventos: list[dict]) -> list[tuple[datetime, datetime]]:
    pausas, parou = [], None
    for e in eventos:
        if e.get("event") != "timer":
            continue
        if str(e.get("event_type")).startswith("stop"):
            parou = parou or e["timestamp"]
        elif e.get("event_type") == "start" and parou:
            pausas.append((parou, e["timestamp"]))
            parou = None
    return pausas


def _pontos(registros: list[dict], eventos: list[dict]) -> list[Ponto]:
    validos = [r for r in registros if r.get("distance") is not None and r.get("timestamp")]
    if not validos:
        return []
    comeco, pausas = validos[0]["timestamp"], _pausas(eventos)
    pontos: list[Ponto] = []
    for r in validos:
        agora = r["timestamp"]
        parado = sum(max(0.0, (min(fim, agora) - max(de, comeco)).total_seconds()) for de, fim in pausas)
        ponto = Ponto((agora - comeco).total_seconds() - parado, r["distance"], r.get("power"))
        # Uma falha do sensor pode fazer a distância ou o relógio voltar.
        if not pontos or (
            ponto.segundo >= pontos[-1].segundo and ponto.distancia_m >= pontos[-1].distancia_m
        ):
            pontos.append(ponto)
    return pontos


def _zonas(mensagens: list[dict]) -> list[int] | None:
    for m in mensagens:
        tempos = m.get("time_in_hr_zone")
        # A primeira posição é o tempo abaixo da Z1, e a última, acima da Z5.
        if m.get("reference_mesg") == "session" and tempos and len(tempos) >= 6:
            zonas = [t or 0 for t in tempos[1:6]]
            zonas[4] += sum(t or 0 for t in tempos[6:])
            return [round(z) for z in zonas] if any(zonas) else None
    return None


def _volta(numero: int, v: dict) -> dict | None:
    distancia, duracao = v.get("total_distance"), v.get("total_timer_time")
    if distancia is None or duracao is None:
        return None
    return {
        "numero": numero,
        "distancia_m": round(distancia),
        "duracao_s": round(duracao),
        "fc_media": v.get("avg_heart_rate"),
        "potencia_media": v.get("avg_power"),
    }


def ler(conteudo: bytes) -> Arquivo:
    decodificador = Decoder(Stream.from_byte_array(bytearray(conteudo)))
    if not decodificador.is_fit():
        raise ArquivoInvalido("O arquivo da atividade não é um FIT")
    # Um arquivo cortado ainda pode trazer dados bons antes do erro.
    m, _ = decodificador.read()
    voltas = (_volta(i, v) for i, v in enumerate(m.get("lap_mesgs", []), 1))
    return Arquivo(
        voltas=[v for v in voltas if v],
        zonas_s=_zonas(m.get("time_in_zone_mesgs", [])),
        pontos=_pontos(m.get("record_mesgs", []), m.get("event_mesgs", [])),
    )


def ritmo_por_km(pontos: list[Ponto]) -> list[int]:
    """Segundos em cada quilômetro completo. O trecho final incompleto fica de fora."""
    marcas = [0.0]
    for a, b in zip(pontos, pontos[1:], strict=False):
        while b.distancia_m >= len(marcas) * KM:
            falta = (len(marcas) * KM - a.distancia_m) / (b.distancia_m - a.distancia_m)
            marcas.append(a.segundo + falta * (b.segundo - a.segundo))
    return [round(fim - inicio) for inicio, fim in zip(marcas, marcas[1:], strict=False)]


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
