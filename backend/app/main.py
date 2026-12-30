from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from . import (
    chave,
    clientes,
    conta,
    dados,
    envio,
    google,
    metas,
    pagamentos,
    planilha,
    plano,
    sincronizacao,
)
from .banco import Sessao
from .rotas import rotas

app = FastAPI(title="Monitoramento esportivo", version="0.1.0")
app.include_router(conta.rotas)
app.include_router(google.rotas)
# Cada rota daqui exige a conta do administrador, por conta.exigir_admin.
app.include_router(clientes.rotas)
# Toda rota de dados exige sessão e plano em dia. Rotas novas em rotas.py já nascem protegidas e limitadas ao
# plano. A chave do Garmin, a exportação e a exclusão dos dados continuam abertas com o plano vencido.
EM_DIA = [Depends(conta.exigir_token), Depends(plano.exigir_em_dia)]
DO_PLANO = [*EM_DIA, Depends(plano.limitar_ao_plano)]
app.include_router(rotas, dependencies=DO_PLANO)
app.include_router(chave.rotas, dependencies=[Depends(conta.exigir_token)])
app.include_router(dados.rotas, dependencies=[Depends(conta.exigir_token)])
app.include_router(envio.rotas, dependencies=EM_DIA)
app.include_router(metas.rotas, dependencies=DO_PLANO)
app.include_router(pagamentos.rotas)
app.include_router(pagamentos.rotas_do_aviso)
app.include_router(planilha.rotas, dependencies=DO_PLANO)
app.include_router(sincronizacao.rotas, dependencies=[Depends(conta.exigir_token)])


@app.exception_handler(RequestValidationError)
def pedido_invalido(_: Request, erro: RequestValidationError) -> JSONResponse:
    """A resposta padrão repete o que foi enviado, o que incluiria a senha e o código do Google."""
    detalhes = [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in erro.errors()]
    return JSONResponse({"detail": detalhes}, status_code=422)


@app.get("/saude", tags=["operação"])
def saude(s: Sessao) -> dict[str, str]:
    """Responde se o backend e o banco estão no ar."""
    s.execute(text("SELECT 1"))
    return {"situacao": "ok"}
