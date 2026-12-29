"""Garmin de mentira, neste computador. Todas as respostas são inventadas."""

import base64
import json
import threading
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
from urllib.parse import parse_qs, urlparse
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from garmin_fit_sdk import Encoder, Profile

from app.garmin import cliente

CHAVE = "chave-de-teste"
DIA = date(2026, 12, 28)
SONO = "/sleep-service/sleep/dailySleepSummariesByDate"
HRV = "/hrv-service/hrv/daily"
BATERIA = "/wellness-service/wellness/bodyBattery/reports/daily"
RESUMOS = "/usersummary-service/v2/dailysummaries"
VO2 = "/metrics-service/metrics/maxmet/daily"
ATIVIDADES = "/activitylist-service/activities/search/activities"
ARQUIVO = "/download-service/files/activity"


def noite(dia: str, **outros) -> dict:
    return {
        "calendarDate": dia,
        "sleepTimeSeconds": 27_000,
        "sleepStartTimestampGMT": f"{dia}T02:00:00.0",
        "sleepEndTimestampGMT": f"{dia}T09:40:00.0",
        "sleepEndTimestampLocal": f"{dia}T06:40:00.0",
        "deepSleepSeconds": 5400,
        "lightSleepSeconds": 15_000,
        "remSleepSeconds": 6600,
        "awakeSleepSeconds": 0,
        "sleepScores": {"overall": {"value": 81}},
    } | outros


def corrida(numero: int, **outros) -> dict:
    return {
        "activityId": numero,
        "activityName": "Corrida inventada",
        "startTimeGMT": "2026-12-29 02:40:00",
        "startTimeLocal": "2026-12-28 23:40:00",
        "activityType": {"typeKey": "trail_running", "typeId": 6, "parentTypeId": 1},
        "distance": 10_012.4,
        "duration": 3000.6,
        "averageHR": 148.0,
        "activityTrainingLoad": 92.5,
        **{f"hrTimeInZone_{z}": z * 100.0 for z in range(1, 6)},
    } | outros


def arquivo_fit(
    metros_por_s: float = 3.0,
    pausa_s: int = 0,
    potencia: int | None = None,
    segundos=1400,
    posicao: Callable[[int], dict] = lambda _: {},
    leitura: Callable[[int], dict] = lambda _: {},
    sessoes: tuple[dict, ...] = (),
    tipo: str = "activity",
    desvio_min: int | None = None,
) -> bytes:
    """Atividade em ritmo constante, com uma pausa opcional no segundo 100.
    `posicao` dá a latitude e a longitude de cada segundo, em semicírculos,
    `leitura`, o que mais o relógio gravou nele, e `sessoes`, o resumo da atividade.
    `desvio_min` é o fuso do lugar."""
    comeco, m = datetime(2026, 12, 28, 9, tzinfo=UTC), Profile["mesg_num"]
    e = Encoder()
    e.write_mesg({"mesg_num": m["FILE_ID"], "type": tipo, "time_created": comeco})
    e.write_mesg({"mesg_num": m["EVENT"], "timestamp": comeco, "event": "timer", "event_type": "start"})
    for i in range(segundos + 1):
        agora = comeco + timedelta(seconds=i + (pausa_s if i > 100 else 0))
        registro = {"mesg_num": m["RECORD"], "timestamp": agora, "distance": i * metros_por_s}
        registro |= posicao(i) | leitura(i)
        e.write_mesg(registro | ({} if potencia is None else {"power": potencia}))
        if i == 100 and pausa_s:
            for tipo, quando in (("stop_all", agora), ("start", agora + timedelta(seconds=pausa_s))):
                e.write_mesg(
                    {"mesg_num": m["EVENT"], "timestamp": quando, "event": "timer", "event_type": tipo}
                )
    for _ in range(2):
        e.write_mesg(
            {
                "mesg_num": m["LAP"],
                "timestamp": comeco,
                "total_distance": 1000.0,
                "total_timer_time": 333.0,
                "avg_heart_rate": 150,
                "max_heart_rate": 171,
                "avg_cadence": 86,
                "avg_fractional_cadence": 0.5,
                "total_ascent": 12,
            }
        )
    for sessao in sessoes:
        e.write_mesg({"mesg_num": m["SESSION"], "timestamp": comeco, "start_time": comeco} | sessao)
    e.write_mesg(
        {
            "mesg_num": m["TIME_IN_ZONE"],
            "timestamp": comeco,
            "reference_mesg": "session",
            "reference_index": 0,
            "time_in_hr_zone": [9.0, 10.0, 20.0, 30.0, 40.0, 50.0, 5.0],
        }
    )
    if desvio_min is not None:
        local = comeco + timedelta(minutes=desvio_min)
        e.write_mesg({"mesg_num": m["ACTIVITY"], "timestamp": comeco, "local_timestamp": local})
    return bytes(e.close())


CORRIDA = {
    "sport": "running",
    "sport_profile_name": "Trilha inventada",
    "total_timer_time": 1400.0,
    "total_distance": 4200.0,
    "avg_heart_rate": 148,
    "avg_cadence": 85,
    "training_load_peak": 92.5,
}
PEDAL = {"sport": "cycling", "total_timer_time": 1400.0, "total_distance": 11_200.0, "avg_power": 180}


def treino_fit(resumo: dict = CORRIDA, desvio_min: int | None = -180, **outros) -> bytes:
    """Um arquivo como o que a pessoa exporta do Garmin Connect, com dados inventados."""
    return arquivo_fit(sessoes=(resumo,), desvio_min=desvio_min, **{"posicao": rumo_ao_norte} | outros)


def rumo_ao_norte(segundo: int) -> dict:
    """3 m/s em linha reta, a partir de 15° S e 45° O, que são contas redondas em semicírculos."""
    return {"position_lat": round((-15 + segundo * 3 / 111_320) * 2**31 / 180), "position_long": -(2**29)}


def pacote(conteudo: bytes, nome: str = "1_ACTIVITY.fit") -> bytes:
    saida = BytesIO()
    with ZipFile(saida, "w", ZIP_DEFLATED) as z:
        z.writestr(nome, conteudo)
    return saida.getvalue()


class GarminFalso:
    """`respostas` liga cada endereço a um valor ou a uma função do pedido. Um número é um código de erro.
    `falhas` é a fila de códigos devolvidos antes de responder de verdade."""

    def __init__(self) -> None:
        self.respostas: dict = {}
        self.falhas: dict[str, list[int]] = {}
        self.pedidos: list[tuple[str, dict]] = []
        self.trocas = 0
        self.validade_s = 86_400
        self.token_aceito = ""

    def novo_token(self) -> str:
        self.trocas += 1
        corpo = json.dumps({"exp": time.time() + self.validade_s, "n": self.trocas}).encode()
        self.token_aceito = f"a.{base64.urlsafe_b64encode(corpo).decode().rstrip('=')}.b"
        return self.token_aceito

    def responder(self, metodo: str, endereco: str, autorizacao: str) -> tuple[int, bytes]:
        partes = urlparse(endereco)
        rota = next((r for r in self.respostas if partes.path.startswith(r)), partes.path)
        if metodo == "POST":
            rota = "token"
        else:
            self.pedidos.append((partes.path, {k: v[0] for k, v in parse_qs(partes.query).items()}))
        if self.falhas.get(rota):
            return self.falhas[rota].pop(0), b"dado-pessoal"
        if metodo == "POST":
            certo = autorizacao == f"ApiKey {CHAVE}"
            return (200, self.novo_token().encode()) if certo else (401, b"dado-pessoal")
        if autorizacao != f"Bearer {self.token_aceito}":
            return 401, b"dado-pessoal"
        valor = self.respostas.get(rota)
        if callable(valor):
            valor = valor(self.pedidos[-1])
        if isinstance(valor, int):
            return valor, b"dado-pessoal"
        if valor is None:
            return 204, b""
        return 200, valor if isinstance(valor, bytes) else json.dumps(valor).encode()


def atendente(garmin: GarminFalso) -> type[BaseHTTPRequestHandler]:
    class Atender(BaseHTTPRequestHandler):
        def atender(self):
            codigo, corpo = garmin.responder(self.command, self.path, self.headers["Authorization"])
            self.send_response(codigo)
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        do_GET = do_POST = atender

        def log_message(self, *_):
            pass

    return Atender


@pytest.fixture
def falso(monkeypatch):
    garmin = GarminFalso()
    http = HTTPServer(("127.0.0.1", 0), atendente(garmin))
    threading.Thread(target=http.serve_forever, daemon=True).start()
    monkeypatch.setenv("GARMIN_PERSONAL_API_BASE_URL", f"http://127.0.0.1:{http.server_port}")
    monkeypatch.setattr(cliente, "INTERVALO_S", 0)
    monkeypatch.setattr(cliente, "ESPERAS_S", (0, 0))
    yield garmin
    http.shutdown()
    http.server_close()
