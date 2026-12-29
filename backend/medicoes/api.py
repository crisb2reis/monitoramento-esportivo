"""Mede o tempo de cada rota do painel, parado e durante uma sincronização.

createdb painel_medida, uma vez. Depois:
DATABASE_URL=postgresql+psycopg://painel:painel-local@localhost:5434/painel_medida python -m medicoes.api
"""

import os
import random
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from http.server import ThreadingHTTPServer

import httpx
from cryptography.fernet import Fernet

# Descartável. O processo da sincronização recebe a mesma.
os.environ["CHAVE_DE_CIFRAGEM"] = os.environ.get("CHAVE_DE_CIFRAGEM") or Fernet.generate_key().decode()

from sqlalchemy import func, select, update  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import cofre, datas  # noqa: E402
from app.banco import identificar, motor  # noqa: E402
from app.garmin import cliente, sincronizar  # noqa: E402
from app.modelos import Atividade, ConexaoGarmin  # noqa: E402

from . import volume  # noqa: E402

PORTA = 8110
META_MS = 300
VEZES = 100
# Uma tela pede até três rotas juntas.
JUNTOS = 3
ROTAS = {
    "Hoje": "/api/hoje",
    "Treino": "/api/treino",
    "Evolução": "/api/evolucao",
    "Atividades": "/api/atividades?limite=20",
    "Atividade": "/api/atividades/{id}",
    "Calendário": "/api/calendario",
    "Metas": "/api/metas",
    "Comparar": "/api/comparar",
    "Recordes": "/api/recordes",
    "Situação dos dados": "/api/situacao",
    "Conexão do Garmin": "/api/garmin",
    "Sincronização": "/api/sincronizacao",
}


def medir(api: httpx.Client, rotas: dict[str, str]) -> dict[str, float]:
    """O p95 de cada rota, em milissegundos."""
    fila = [nome for nome in rotas for _ in range(VEZES)]
    random.Random(3).shuffle(fila)

    def pedir(nome: str) -> tuple[str, float]:
        comeco = time.perf_counter()
        api.get(rotas[nome]).raise_for_status()
        return nome, (time.perf_counter() - comeco) * 1000

    with ThreadPoolExecutor(JUNTOS) as grupo:
        tempos = list(grupo.map(pedir, fila))
    return {n: sorted(t for nome, t in tempos if nome == n)[VEZES * 95 // 100 - 1] for n in rotas}


def garmin_de_mentira() -> None:
    """Outro processo. Devolve os mesmos treinos, com arquivos de uma hora para ler."""
    sys.path.insert(0, "testes")
    import garmin_falso as g

    falso, hoje = g.GarminFalso(), datas.hoje()
    arquivo = g.pacote(g.arquivo_fit(segundos=3600))

    def lista(pedido: tuple[str, dict]) -> list[dict]:
        de, ate = (date.fromisoformat(pedido[1][c][:10]) for c in ("startDate", "endDate"))
        return [
            g.corrida(
                int(t["id_origem"]),
                startTimeGMT=f"{t['inicio']:%Y-%m-%d %H:%M:%S}",
                startTimeLocal=f"{t['inicio'] - timedelta(hours=3):%Y-%m-%d %H:%M:%S}",
                activityType={"typeKey": "running" if t["modalidade"] == "corrida" else "cycling"},
                distance=t["distancia_m"],
                duration=t["duracao_s"],
            )
            for t in volume.treinos(hoje)
            if de <= t["data_local"] <= ate
        ]

    falso.respostas = {g.ATIVIDADES: lista, g.ARQUIVO: arquivo}
    http = ThreadingHTTPServer(("127.0.0.1", 0), g.atendente(falso))
    threading.Thread(target=http.serve_forever, daemon=True).start()
    os.environ["GARMIN_PERSONAL_API_BASE_URL"] = f"http://127.0.0.1:{http.server_port}"
    # Sem as pausas entre os pedidos, pesa mais do que uma sincronização de verdade.
    cliente.INTERVALO_S = 0
    with Session(motor) as s:
        identificar(s, 1)
        s.execute(update(Atividade).values(arquivo_lido_em=None))
        comum = {"vence_em": hoje + timedelta(days=90), "cadastrada_em": datetime.now(UTC)}
        s.merge(ConexaoGarmin(usuario_id=1, chave_cifrada=cofre.cifrar(g.CHAVE), **comum))
        s.commit()
        print("Sincronização:", sincronizar.sincronizar(s, g.CHAVE))


def lidos() -> int:
    with Session(motor) as s:
        identificar(s, 1)
        return s.scalar(select(func.count()).where(Atividade.arquivo_lido_em.is_not(None)))


def principal() -> None:
    volume.encher()
    api_no_ar = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORTA), "--log-level", "warning"]
    )
    sincronizacao = None
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{PORTA}", trust_env=False, timeout=30) as api:
            for _ in range(100):
                try:
                    api.get("/saude")
                    break
                except httpx.ConnectError:
                    time.sleep(0.1)
            conta = api.post("/api/sessoes", json={"usuario": "medida", "senha": volume.SENHA})
            api.headers["Authorization"] = f"Bearer {conta.raise_for_status().json()['token']}"
            id_ = api.get("/api/atividades").json()["itens"][0]["id"]
            rotas = {nome: rota.format(id=id_) for nome, rota in ROTAS.items()}
            medir(api, rotas)
            parado = medir(api, rotas)
            sincronizacao = subprocess.Popen([sys.executable, "-m", "medicoes.api", "sincronizar"])
            while lidos() in (0, volume.TREINOS):
                if sincronizacao.poll() is not None:
                    raise SystemExit("A sincronização terminou antes da medição.")
                time.sleep(0.2)
            antes = lidos()
            durante = medir(api, rotas)
            depois = lidos()
            if sincronizacao.poll() is not None:
                raise SystemExit("A sincronização terminou no meio da medição.")
    finally:
        for processo in (sincronizacao, api_no_ar):
            if processo:
                processo.terminate()
                processo.wait()
    print(f"Durante a segunda medição, a sincronização leu {depois - antes} arquivos de treino.\n")
    print("| Rota | p95 parado | p95 sincronizando |\n| --- | --- | --- |")
    for nome in rotas:
        print(f"| {nome} | {parado[nome]:.0f} ms | {durante[nome]:.0f} ms |")
    if max(*parado.values(), *durante.values()) > META_MS:
        raise SystemExit(f"Alguma rota passou da meta de {META_MS} ms.")


if __name__ == "__main__":
    garmin_de_mentira() if sys.argv[1:] == ["sincronizar"] else principal()
