from fastapi import FastAPI
from sqlalchemy import text

from .banco import Sessao
from .rotas import rotas

app = FastAPI(title="Monitoramento esportivo", version="0.1.0")
app.include_router(rotas)


@app.get("/saude", tags=["operação"])
def saude(s: Sessao) -> dict[str, str]:
    """Responde se o backend e o banco estão no ar."""
    s.execute(text("SELECT 1"))
    return {"situacao": "ok"}
